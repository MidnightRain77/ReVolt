package com.revolt.gateway.appraisal;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.adapters.DmsRepairOrder;
import com.revolt.gateway.adapters.DmsRepairOrderRepository;
import com.revolt.gateway.alert.Alert;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.alert.AlertType;
import com.revolt.gateway.evidence.Evidence;
import com.revolt.gateway.evidence.EvidenceRepository;
import com.revolt.gateway.timeline.TimelineState;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.temporal.ChronoUnit;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Appraisal, timeline and alert endpoints (CLAUDE.md §10). */
@RestController
@RequestMapping(path = "/api", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Appraisals", description = "Run and read battery appraisals, timelines and alerts")
public class AppraisalController {

  private final AppraisalService appraisals;
  private final AppraisalRepository appraisalRepository;
  private final TimelineStateRepository timelines;
  private final AlertRepository alerts;
  private final VehicleService vehicles;
  private final EvidenceRepository evidence;
  private final DmsRepairOrderRepository dmsOrders;

  public AppraisalController(
      AppraisalService appraisals,
      AppraisalRepository appraisalRepository,
      TimelineStateRepository timelines,
      AlertRepository alerts,
      VehicleService vehicles,
      EvidenceRepository evidence,
      DmsRepairOrderRepository dmsOrders) {
    this.appraisals = appraisals;
    this.appraisalRepository = appraisalRepository;
    this.timelines = timelines;
    this.alerts = alerts;
    this.vehicles = vehicles;
    this.evidence = evidence;
    this.dmsOrders = dmsOrders;
  }

  @PostMapping("/vehicles/{vin}/appraisals")
  @Operation(
      summary = "Run a full appraisal",
      description =
          "Gathers the stored evidence, the MOCK book value, the cohort SoH_ref and the recall "
              + "state, calls the ml-service, then stores the appraisal, timeline, alerts and any "
              + "acquisition lead.")
  public AppraisalView appraise(@PathVariable String vin, Authentication authentication) {
    return appraisals.appraise(vin, authentication.getName());
  }

  @GetMapping("/appraisals/recent")
  @org.springframework.transaction.annotation.Transactional(readOnly = true)
  @Operation(
      summary = "Most recent appraisals, newest first",
      description = "Feeds the appraiser console's recent-appraisals table.")
  public List<AppraisalSummary> recent(
      @RequestParam(name = "limit", defaultValue = "20") int limit) {
    int capped = Math.max(1, Math.min(limit, 100));
    return appraisalRepository.findAllByOrderByCreatedAtDesc().stream()
        .limit(capped)
        .map(AppraisalSummary::from)
        .toList();
  }

  @GetMapping("/vehicles/{vin}/appraisals/latest")
  @Operation(summary = "Read the latest appraisal for a VIN")
  public AppraisalView latest(@PathVariable String vin) {
    return appraisals.latest(vin);
  }

  @GetMapping("/vehicles/{vin}/timeline")
  @org.springframework.transaction.annotation.Transactional(readOnly = true)
  @Operation(
      summary = "Read the battery timeline",
      description =
          "The stored Kalman state, the measured service-lane readings and the latest forecast "
              + "curve with its warranty floor and end date.")
  public TimelineView timeline(@PathVariable String vin) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    TimelineState state =
        timelines
            .findById(vehicle.getId())
            .orElseThrow(
                () ->
                    new com.revolt.gateway.common.NotFoundException(
                        "No timeline for VIN " + vehicle.getVin()));
    Appraisal latest =
        appraisalRepository
            .findFirstByVehicleVinOrderByCreatedAtDesc(vehicle.getVin())
            .orElse(null);
    JsonNode payload = latest == null ? null : latest.getPayload();
    return new TimelineView(
        vehicle.getVin(),
        state.getT(),
        state.getSoh(),
        state.getRate(),
        state.getCov(),
        state.getUpdatedAt(),
        payload == null ? null : payload.path("forecast"),
        payload == null ? null : payload.path("warranty"),
        readings(vehicle));
  }

  /**
   * Measured SoH over time, from every source the service lane has: uploaded service history, OBD
   * snapshots and the DMS repair-order feed. The chart plots these as dots against the Kalman
   * forecast; readings from before a pack replacement are discarded (§7.5).
   */
  private List<TimelineReading> readings(Vehicle vehicle) {
    LocalDate start =
        vehicle.getPackReplacedOn() != null
            ? vehicle.getPackReplacedOn()
            : vehicle.getInServiceDate();
    Map<String, TimelineReading> unique = new LinkedHashMap<>();

    for (Evidence row : evidence.findByVehicleVinOrderByCapturedAtDesc(vehicle.getVin())) {
      switch (row.getType()) {
        case SERVICE_HISTORY -> {
          JsonNode visits = row.getPayload().path("visits");
          if (!visits.isArray()) {
            visits = row.getPayload();
          }
          if (visits.isArray()) {
            for (JsonNode visit : visits) {
              addReading(
                  unique,
                  start,
                  parseDate(visit.path("visited_at").asText(null)),
                  visit.path("soce_pct"),
                  "service visit");
            }
          }
        }
        case OBD_SNAPSHOT ->
            addReading(
                unique,
                start,
                row.getCapturedAt().atZone(ZoneOffset.UTC).toLocalDate(),
                row.getPayload().path("soce_pct"),
                "OBD read");
        default -> {
          // Charging sessions are not SoH measurements, and a recall is not a reading.
        }
      }
    }

    for (DmsRepairOrder order : dmsOrders.findByVinOrderByOpenedOnDesc(vehicle.getVin())) {
      if (order.getSocePct() != null) {
        addReading(
            unique,
            start,
            order.getOpenedOn(),
            com.fasterxml.jackson.databind.node.DecimalNode.valueOf(order.getSocePct()),
            "DMS repair order");
      }
    }

    return unique.values().stream()
        .sorted(Comparator.comparing(TimelineReading::observedOn))
        .toList();
  }

  private static void addReading(
      Map<String, TimelineReading> unique,
      LocalDate start,
      LocalDate observedOn,
      JsonNode soh,
      String source) {
    if (observedOn == null || soh == null || !soh.isNumber() || observedOn.isBefore(start)) {
      return;
    }
    double value = soh.asDouble();
    BigDecimal tYears =
        BigDecimal.valueOf(ChronoUnit.DAYS.between(start, observedOn) / 365.25)
            .setScale(3, RoundingMode.HALF_UP);
    String key = observedOn + "|" + BigDecimal.valueOf(value).setScale(2, RoundingMode.HALF_UP);
    unique.putIfAbsent(
        key,
        new TimelineReading(
            tYears,
            BigDecimal.valueOf(value).setScale(3, RoundingMode.HALF_UP),
            observedOn,
            source));
  }

  private static LocalDate parseDate(String raw) {
    if (raw == null || raw.isBlank()) {
      return null;
    }
    try {
      return LocalDate.parse(raw.length() > 10 ? raw.substring(0, 10) : raw);
    } catch (RuntimeException ex) {
      return null;
    }
  }

  @GetMapping("/alerts")
  @org.springframework.transaction.annotation.Transactional(readOnly = true)
  @Operation(summary = "Open service-lane alerts")
  public List<AlertView> openAlerts() {
    return alerts.findByStatusOrderByCreatedAtDesc(AlertStatus.OPEN).stream()
        .map(AlertView::from)
        .toList();
  }

  /** One row of the appraiser console's recent-appraisals table. */
  public record AppraisalSummary(
      UUID id,
      String vin,
      boolean synthetic,
      Instant createdAt,
      String route,
      BigDecimal sohMean,
      BigDecimal sohSigma,
      BigDecimal ciLow,
      BigDecimal ciHigh,
      BigDecimal lcb,
      List<String> flags) {

    static AppraisalSummary from(Appraisal appraisal) {
      AppraisalView view = AppraisalView.from(appraisal);
      return new AppraisalSummary(
          view.id(),
          view.vin(),
          view.synthetic(),
          view.createdAt(),
          view.route(),
          view.sohMean(),
          view.sohSigma(),
          view.ciLow(),
          view.ciHigh(),
          view.lcb(),
          view.flags());
    }
  }

  /** One timeline row plus the forecast and measured readings the chart draws. */
  public record TimelineView(
      String vin,
      BigDecimal tYears,
      BigDecimal soh,
      BigDecimal rate,
      JsonNode cov,
      Instant updatedAt,
      JsonNode forecast,
      JsonNode warranty,
      List<TimelineReading> readings) {}

  /** One measured SoH reading, positioned in years since in-service (or pack replacement). */
  public record TimelineReading(
      BigDecimal tYears, BigDecimal soh, LocalDate observedOn, String source) {}

  /** One service-lane alert. */
  public record AlertView(
      UUID id,
      String vin,
      AlertType type,
      AlertStatus status,
      Instant createdAt,
      JsonNode payload) {

    static AlertView from(Alert alert) {
      return new AlertView(
          alert.getId(),
          alert.getVehicle().getVin(),
          alert.getType(),
          alert.getStatus(),
          alert.getCreatedAt(),
          alert.getPayload());
    }
  }
}
