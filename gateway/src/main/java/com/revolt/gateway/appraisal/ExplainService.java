package com.revolt.gateway.appraisal;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.ml.MlDtos;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Plain-language explanations of a stored appraisal (CLAUDE.md §2 rule 5, §15).
 *
 * <p>The gateway only ever sends the stored JSON and stores the returned text. It cannot influence
 * a number: the ml-service's numeric guardrail rejects any answer that contains a value not in the
 * payload, and this service records whether that happened.
 */
@Service
public class ExplainService {

  private static final Logger log = LoggerFactory.getLogger(ExplainService.class);
  private static final int MAX_TEXT = 4000;

  private final AppraisalService appraisals;
  private final MlClient mlClient;
  private final AuditService auditService;

  public ExplainService(AppraisalService appraisals, MlClient mlClient, AuditService auditService) {
    this.appraisals = appraisals;
    this.mlClient = mlClient;
    this.auditService = auditService;
  }

  /** Explains one appraisal for an audience and records the provenance in the audit trail. */
  @Transactional
  public ExplainView explain(UUID appraisalId, String audience, String actor) {
    String normalizedAudience = "customer".equalsIgnoreCase(audience) ? "customer" : "appraiser";
    Appraisal appraisal = appraisals.requireAppraisal(appraisalId);
    JsonNode payload = appraisal.getPayload();

    MlDtos.ExplainResponse response = mlClient.explain(payload, normalizedAudience);
    String text = response.text() == null ? "" : response.text().trim();
    if (text.length() > MAX_TEXT) {
      text = text.substring(0, MAX_TEXT);
    }
    appraisal.setExplanationText(text);
    appraisal.setExplanationGuardrailTriggered(response.guardrailTriggered());

    Map<String, Object> details = new LinkedHashMap<>();
    details.put("audience", normalizedAudience);
    details.put("provider", response.provider());
    details.put("model", response.model());
    details.put("guardrailTriggered", response.guardrailTriggered());
    details.put("cached", response.cached());
    details.put("promptVersion", response.promptVersion());
    details.put("vin", appraisal.getVehicle().getVin());
    auditService.record(actor, AuditAction.EXPLAIN, "APPRAISAL", appraisalId.toString(), details);
    log.info(
        "Explained appraisal {} for {} via {} (guardrail={})",
        appraisalId,
        normalizedAudience,
        response.provider(),
        response.guardrailTriggered());

    return new ExplainView(
        appraisalId.toString(),
        text,
        response.provider(),
        response.model(),
        normalizedAudience,
        response.guardrailTriggered(),
        response.cached(),
        response.promptVersion());
  }

  /** Explains the latest appraisal for a VIN (the customer page always shows the newest one). */
  @Transactional
  public ExplainView explainForVin(String vin, String audience, String actor) {
    AppraisalView latest = appraisals.latest(vin);
    return explain(latest.id(), audience, actor);
  }

  /** The explanation plus how it was produced. */
  public record ExplainView(
      String appraisalId,
      String text,
      String provider,
      String model,
      String audience,
      boolean guardrailTriggered,
      boolean cached,
      String promptVersion) {}
}
