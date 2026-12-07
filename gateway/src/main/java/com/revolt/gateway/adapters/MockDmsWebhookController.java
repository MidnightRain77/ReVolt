package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.evidence.EvidenceCreateRequest;
import com.revolt.gateway.evidence.EvidenceResponse;
import com.revolt.gateway.evidence.EvidenceService;
import com.revolt.gateway.evidence.EvidenceType;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.time.Instant;
import java.time.LocalDate;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * MOCK DMS repair-order webhook (CLAUDE.md §10). A closed RO that recorded a battery SoH becomes
 * Tier C {@code SERVICE_HISTORY} evidence and flows through the same event path as every other
 * upload.
 */
@RestController
@RequestMapping("/api/mock/dms/repair-orders")
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "MOCK — DMS webhook", description = "Synthetic repair orders, not a real DMS")
public class MockDmsWebhookController {

  private final EvidenceService evidence;
  private final ObjectMapper objectMapper;

  public MockDmsWebhookController(EvidenceService evidence, ObjectMapper objectMapper) {
    this.evidence = evidence;
    this.objectMapper = objectMapper;
  }

  @PostMapping
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(summary = "Create Tier C evidence from a mock repair order")
  public EvidenceResponse repairOrder(@Valid @RequestBody DmsRepairOrderRequest request) {
    ObjectNode payload = objectMapper.createObjectNode();
    ArrayNode visits = payload.putArray("visits");
    ObjectNode visit = visits.addObject();
    visit.put("visited_at", request.openedOn().toString());
    visit.put("soce_pct", request.socePct());
    visit.put("odometer_miles", request.odometerMiles());
    if (request.concern() != null) {
      visit.put("concern", request.concern());
    }
    if (request.orderId() != null) {
      visit.put("order_id", request.orderId());
    }
    return evidence.createJson(
        request.vin(),
        new EvidenceCreateRequest(
            EvidenceType.SERVICE_HISTORY, payload, "mock DMS webhook", Instant.now()),
        "mock-dms");
  }

  /** A closed repair order with an OBD reading. */
  public record DmsRepairOrderRequest(
      @NotBlank String vin,
      String orderId,
      @NotNull LocalDate openedOn,
      @NotNull Double socePct,
      @NotNull Double odometerMiles,
      String concern) {}
}
