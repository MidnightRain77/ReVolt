package com.revolt.gateway.certificate;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.appraisal.AppraisalService;
import com.revolt.gateway.appraisal.AppraisalView;
import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.config.EventsProperties;
import com.revolt.gateway.events.ScoreAwaiter;
import com.revolt.gateway.evidence.EvidenceResponse;
import com.revolt.gateway.evidence.EvidenceService;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.MediaType;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/**
 * The public customer offer page (CLAUDE.md §10, §11 screen 3).
 *
 * <p>Everything here is reachable with the link token alone, so it exposes the customer-safe view
 * only: the SoH with its 90% CI, the offer waterfall, the route in plain language and the next
 * Evidence Bonus. Internal flags, SHAP contributions and source weights stay behind the login.
 */
@RestController
@RequestMapping(path = "/api/public/offer/{token}", produces = MediaType.APPLICATION_JSON_VALUE)
@Tag(name = "Public offer", description = "Customer-safe offer view and evidence upload")
public class PublicOfferController {

  private final CustomerLinkService customerLinks;
  private final AppraisalService appraisals;
  private final EvidenceService evidence;
  private final VehicleService vehicles;
  private final ScoreAwaiter awaiter;
  private final EventsProperties events;
  private final com.revolt.gateway.appraisal.ExplainService explanations;

  public PublicOfferController(
      CustomerLinkService customerLinks,
      AppraisalService appraisals,
      EvidenceService evidence,
      VehicleService vehicles,
      ScoreAwaiter awaiter,
      EventsProperties events,
      com.revolt.gateway.appraisal.ExplainService explanations) {
    this.customerLinks = customerLinks;
    this.appraisals = appraisals;
    this.evidence = evidence;
    this.vehicles = vehicles;
    this.awaiter = awaiter;
    this.events = events;
    this.explanations = explanations;
  }

  @PostMapping(path = "/explain", produces = MediaType.APPLICATION_JSON_VALUE)
  @Operation(
      summary = "Explain this offer to the customer in plain language",
      description =
          "Customer-safe explanation of the latest appraisal behind the link. The numeric "
              + "guardrail runs in the ml-service; no internal flags are exposed.")
  public com.revolt.gateway.appraisal.ExplainService.ExplainView explain(
      @PathVariable String token) {
    CustomerLinkService.ActiveLink link = customerLinks.requireActive(token);
    return explanations.explainForVin(link.vin(), "customer", "customer-link");
  }

  @GetMapping
  @Transactional(readOnly = true)
  @Operation(summary = "Read the customer offer behind a link")
  public PublicOfferView offer(@PathVariable String token) {
    CustomerLinkService.ActiveLink link = customerLinks.requireActive(token);
    AppraisalView appraisal = appraisals.latest(link.vin());
    Vehicle vehicle = vehicles.requireVehicle(link.vin());
    return PublicOfferView.from(appraisal, link.expiresAt(), modelLabel(vehicle));
  }

  @PostMapping(
      path = "/evidence",
      consumes = MediaType.MULTIPART_FORM_DATA_VALUE,
      produces = MediaType.APPLICATION_JSON_VALUE)
  @Operation(
      summary = "Upload charging history and see the Evidence Bonus",
      description =
          "Stores the CSV as Tier B evidence, re-appraises the vehicle and returns the new offer "
              + "with the dollar difference against the offer on the link.")
  public CustomerEvidenceResponse uploadEvidence(
      @PathVariable String token, @RequestParam("file") MultipartFile file) {
    CustomerLinkService.ActiveLink link = customerLinks.requireActive(token);
    if (file == null || file.isEmpty()) {
      throw new BadRequestException("A CSV file is required in the 'file' form part");
    }
    String vin = link.vin();
    double previousOffer = link.offerUsd();
    EvidenceResponse stored =
        evidence.createChargeSessionsCsv(
            vin, file, "customer upload (offer link)", null, "customer-link");

    // The upload is an event; wait briefly for the re-score so the page can animate the bonus,
    // then fall back to the latest stored appraisal if the consumer is slow or down.
    AppraisalView rescored = awaiter.await(stored.eventId(), events.awaitTimeout());
    AppraisalView updated = rescored != null ? rescored : appraisals.latest(vin);
    JsonNode offer = updated.payload().path("offer");
    double newOffer = offer.path("offer_usd").asDouble(0);
    return new CustomerEvidenceResponse(
        stored.id(),
        stored.rowCount(),
        BigDecimal.valueOf(previousOffer),
        BigDecimal.valueOf(newOffer),
        BigDecimal.valueOf(newOffer - previousOffer),
        updated);
  }

  private static String modelLabel(Vehicle vehicle) {
    if (vehicle.getEvModel() == null) {
      return vehicle.getVin();
    }
    return vehicle.getEvModel().getMake()
        + " "
        + vehicle.getEvModel().getModel()
        + " "
        + vehicle.getModelYear();
  }

  /** Customer-safe appraisal view; no flags, no contributions, no SHAP. */
  public record PublicOfferView(
      String vin,
      String model,
      Instant expiresAt,
      boolean synthetic,
      BigDecimal sohMean,
      BigDecimal sohSigma,
      BigDecimal ciLow,
      BigDecimal ciHigh,
      BigDecimal lcb,
      BigDecimal vBookUsd,
      BigDecimal batteryAdjUsd,
      BigDecimal reserveUsd,
      BigDecimal offerUsd,
      String route,
      List<String> reasons,
      String nextEvidence,
      BigDecimal nextAchievableBonusUsd,
      JsonNode ladder) {

    static PublicOfferView from(AppraisalView appraisal, Instant expiresAt, String model) {
      JsonNode offer = appraisal.payload().path("offer");
      JsonNode ladder = appraisal.payload().path("ladder");
      JsonNode bonus = ladder.path("next_achievable_bonus_usd");
      String nextEvidence =
          ladder.path("next_evidence").isTextual() ? ladder.path("next_evidence").asText() : null;
      return new PublicOfferView(
          appraisal.vin(),
          model,
          expiresAt,
          appraisal.synthetic(),
          appraisal.sohMean(),
          appraisal.sohSigma(),
          appraisal.ciLow(),
          appraisal.ciHigh(),
          appraisal.lcb(),
          decimal(offer.path("v_book_usd")),
          decimal(offer.path("battery_adj_usd")),
          decimal(offer.path("reserve_usd")),
          decimal(offer.path("offer_usd")),
          appraisal.route(),
          appraisal.reasons(),
          nextEvidence,
          bonus.isNumber()
              ? BigDecimal.valueOf(bonus.asDouble())
              : estimateNextBonus(ladder, appraisal, nextEvidence),
          ladder);
    }

    /**
     * "Up to $X more": the model deliberately declines to price evidence it has not seen, so this
     * uses its own dollars-per-SoH-point against the gap between the mean and the lower confidence
     * bound the offer is priced on. That gap is exactly what tighter evidence can recover, and the
     * figure is labelled "up to" on the customer page.
     */
    private static BigDecimal estimateNextBonus(
        JsonNode ladder, AppraisalView appraisal, String nextEvidence) {
      if (nextEvidence == null) {
        return null;
      }
      JsonNode k = ladder.path("steps").path(0).path("offer").path("k_usd_per_soh_pt");
      if (!k.isNumber()) {
        return null;
      }
      double estimate =
          k.asDouble() * (appraisal.sohMean().doubleValue() - appraisal.lcb().doubleValue());
      return estimate > 0
          ? BigDecimal.valueOf(estimate).setScale(2, RoundingMode.HALF_UP)
          : BigDecimal.ZERO;
    }

    private static BigDecimal decimal(JsonNode node) {
      return BigDecimal.valueOf(node.asDouble(0));
    }
  }

  /** The upload result: what changed, and by how much. */
  public record CustomerEvidenceResponse(
      UUID evidenceId,
      Integer rowCount,
      BigDecimal previousOfferUsd,
      BigDecimal offerUsd,
      BigDecimal evidenceBonusUsd,
      AppraisalView appraisal) {}
}
