package com.revolt.gateway.servicevisit;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.config.DemoProperties;
import com.revolt.gateway.config.EventsProperties;
import com.revolt.gateway.evidence.EvidenceCreateRequest;
import com.revolt.gateway.evidence.EvidenceResponse;
import com.revolt.gateway.evidence.EvidenceService;
import com.revolt.gateway.evidence.EvidenceType;
import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.ml.MlDtos;
import com.revolt.gateway.timeline.TimelineState;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.time.Instant;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * Service-lane intake (CLAUDE.md §10, §7.6). Writes an OBD snapshot and lets the event loop
 * re-score; the browser learns about it through SSE.
 */
@RestController
@RequestMapping(path = "/api/vehicles/{vin}/service-visits")
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Service lane", description = "Service-visit readings and the demo simulator")
public class ServiceVisitController {

  private final VehicleService vehicles;
  private final TimelineStateRepository timelines;
  private final MlClient ml;
  private final EvidenceService evidence;
  private final DemoProperties demo;
  private final EventsProperties events;
  private final ObjectMapper objectMapper;

  public ServiceVisitController(
      VehicleService vehicles,
      TimelineStateRepository timelines,
      MlClient ml,
      EvidenceService evidence,
      DemoProperties demo,
      EventsProperties events,
      ObjectMapper objectMapper) {
    this.vehicles = vehicles;
    this.timelines = timelines;
    this.ml = ml;
    this.evidence = evidence;
    this.demo = demo;
    this.events = events;
    this.objectMapper = objectMapper;
  }

  @PostMapping
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(
      summary = "Record a service-visit OBD reading",
      description =
          "With DEMO_MODE on, an empty body asks the ml-service simulator for the next plausible "
              + "reading from the stored timeline. The evidence event drives a re-score and an SSE "
              + "update.")
  public ServiceVisitResponse record(
      @PathVariable String vin,
      @Valid @RequestBody(required = false) ServiceVisitRequest request,
      Authentication authentication) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    boolean empty =
        request == null
            || (request.socePct() == null
                && request.cellVoltagesV() == null
                && request.packTempC() == null);
    boolean simulated = empty;
    double soce;
    ObjectNode payload = objectMapper.createObjectNode();

    if (empty) {
      if (!demo.demoMode()) {
        throw new com.revolt.gateway.common.BadRequestException(
            "soce_pct is required unless DEMO_MODE can simulate the next reading");
      }
      TimelineState state =
          timelines
              .findById(vehicle.getId())
              .orElseThrow(
                  () ->
                      new com.revolt.gateway.common.ConflictException(
                          "Appraise this vehicle first so a timeline exists to simulate from"));
      double sigma = covarianceSigma(state.getCov());
      MlDtos.SimNextObdResponse next =
          ml.nextObd(
              new MlDtos.SimNextObdRequest(
                  state.getT().doubleValue(),
                  state.getSoh().doubleValue(),
                  state.getRate().doubleValue(),
                  sigma,
                  events.simHorizonYears()));
      soce = next.socePct();
      payload.put("pack_temp_c", 26.0);
    } else {
      soce =
          request.socePct() != null
              ? request.socePct()
              : 100.0 - (vehicle.getOdometerMiles() / 12000.0);
      if (request.cellVoltagesV() != null) {
        var cells = payload.putArray("cell_voltages_v");
        request.cellVoltagesV().forEach(cells::add);
      }
      if (request.packTempC() != null) {
        payload.put("pack_temp_c", request.packTempC());
      }
    }
    soce = Math.max(55.0, Math.min(100.0, soce));
    payload.put("soce_pct", Math.round(soce * 100.0) / 100.0);
    payload.put("captured_at", Instant.now().toString());

    Instant capturedAt =
        request != null && request.capturedAt() != null ? request.capturedAt() : Instant.now();
    EvidenceResponse stored =
        evidence.createJson(
            vin,
            new EvidenceCreateRequest(
                EvidenceType.OBD_SNAPSHOT, payload, "service lane", capturedAt),
            authentication.getName());
    return new ServiceVisitResponse(
        stored, simulated, payload.path("soce_pct").asDouble(), stored.eventId());
  }

  private static double covarianceSigma(JsonNode cov) {
    if (cov != null && cov.isArray() && !cov.isEmpty()) {
      JsonNode first = cov.get(0);
      if (first != null && first.isArray() && !first.isEmpty() && first.get(0).isNumber()) {
        return Math.sqrt(Math.max(0.0, first.get(0).asDouble()));
      }
    }
    return 1.0;
  }
}
