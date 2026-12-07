package com.revolt.gateway.appraisal;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * One stored appraisal as the API returns it (CLAUDE.md §10 {@code POST
 * /vehicles/{vin}/appraisals}).
 *
 * <p>Every number carries its uncertainty (§2.2): {@code sohMean} is never returned without {@code
 * sohSigma} and the 90% CI. {@code payload} is the complete ml-service answer, so a client can
 * render the SHAP panel, the forecast and the Evidence Bonus ladder without a second call.
 */
public record AppraisalView(
    UUID id,
    String vin,
    boolean synthetic,
    Instant createdAt,
    String createdBy,
    String modelVersion,
    String configHash,
    List<String> evidenceIds,
    BigDecimal sohMean,
    BigDecimal sohSigma,
    BigDecimal ciLow,
    BigDecimal ciHigh,
    BigDecimal lcb,
    List<String> flags,
    String route,
    List<String> reasons,
    JsonNode contributions,
    JsonNode forecast,
    JsonNode offer,
    JsonNode ladder,
    JsonNode alerts,
    JsonNode payload,
    String explanationText,
    boolean explanationGuardrailTriggered) {

  private static final ObjectMapper MAPPER = new ObjectMapper();

  static AppraisalView from(Appraisal appraisal) {
    JsonNode payload = appraisal.getPayload();
    JsonNode fusion = payload.path("fusion");
    return new AppraisalView(
        appraisal.getId(),
        appraisal.getVehicle().getVin(),
        appraisal.getVehicle().isSynthetic(),
        appraisal.getCreatedAt(),
        appraisal.getCreatedBy(),
        appraisal.getModelVersion(),
        appraisal.getConfigHash(),
        textList(appraisal.getEvidenceIds()),
        appraisal.getSohMean(),
        appraisal.getSohSigma(),
        appraisal.getCiLow(),
        appraisal.getCiHigh(),
        decimal(fusion.path("lcb"), appraisal.getCiLow()),
        textList(appraisal.getFlags()),
        appraisal.getRoute() == null ? null : appraisal.getRoute().name(),
        textList(payload.path("route").path("reasons")),
        appraisal.getContributions(),
        appraisal.getForecast(),
        appraisal.getOffer(),
        payload.path("ladder"),
        payload.path("alerts"),
        payload,
        appraisal.getExplanationText(),
        appraisal.isExplanationGuardrailTriggered());
  }

  private static List<String> textList(JsonNode node) {
    if (node == null || !node.isArray()) {
      return List.of();
    }
    return MAPPER.convertValue(node, new TypeReference<List<String>>() {});
  }

  private static BigDecimal decimal(JsonNode node, BigDecimal fallback) {
    return node.isNumber() ? BigDecimal.valueOf(node.asDouble()) : fallback;
  }
}
