package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.common.Vins;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * MOCK Vehicle Acquisition AI receiver (CLAUDE.md §10).
 *
 * <p>The mock adapter POSTs leads here and they are stored in {@code acquisition_lead}, so the
 * integration is visible end to end: the appraiser generates a car, the appraisal raises an
 * acquisition signal, and the lead shows up here. The receiver itself is unauthenticated (it is the
 * mock partner's endpoint); reading the leads requires MANAGER+.
 *
 * <p>Every path and tag says MOCK — nothing here talks to Tekion.
 */
@RestController
@RequestMapping("/api/mock/vehicle-acquisition")
@Tag(
    name = "MOCK — Vehicle Acquisition AI",
    description = "Local receiver for acquisition-signal leads. Not a real Tekion integration.")
public class MockAcquisitionController {

  private final AcquisitionLeadRepository leads;

  public MockAcquisitionController(AcquisitionLeadRepository leads) {
    this.leads = leads;
  }

  @PostMapping("/leads")
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(summary = "MOCK: receive one acquisition lead")
  public LeadResponse receive(@RequestBody JsonNode payload) {
    String vin = payload.path("vin").asText("");
    if (vin.isBlank()) {
      throw new BadRequestException("Lead must carry a vin");
    }
    AcquisitionLeadEntity lead = new AcquisitionLeadEntity();
    lead.setVin(Vins.normalize(vin));
    String appraisalId = payload.path("appraisalId").asText("");
    if (!appraisalId.isBlank()) {
      try {
        lead.setAppraisalId(UUID.fromString(appraisalId));
      } catch (IllegalArgumentException ignored) {
        // A lead without a resolvable appraisal is still stored: it is a partner message, not ours.
      }
    }
    lead.setPayload(payload);
    lead.setSource("MOCK vehicle-acquisition webhook");
    lead.setReceivedAt(Instant.now());
    leads.save(lead);
    return LeadResponse.from(lead);
  }

  @GetMapping("/leads")
  @PreAuthorize("hasAnyRole('MANAGER','ADMIN')")
  @Operation(summary = "MOCK: list received acquisition leads (newest first)")
  public List<LeadResponse> list() {
    return leads.findTop100ByOrderByReceivedAtDesc().stream().map(LeadResponse::from).toList();
  }

  /** One stored lead. */
  public record LeadResponse(
      UUID id, String vin, UUID appraisalId, String source, Instant receivedAt, JsonNode payload) {

    static LeadResponse from(AcquisitionLeadEntity lead) {
      return new LeadResponse(
          lead.getId(),
          lead.getVin(),
          lead.getAppraisalId(),
          lead.getSource(),
          lead.getReceivedAt(),
          lead.getPayload());
    }
  }
}
