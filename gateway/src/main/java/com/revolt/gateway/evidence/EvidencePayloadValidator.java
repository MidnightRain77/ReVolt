package com.revolt.gateway.evidence;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.common.FieldErrorItem;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;
import org.springframework.stereotype.Component;

/**
 * Structural validation of an uploaded JSON payload, per evidence type (CLAUDE.md §7.4, §10).
 *
 * <p>Only the fields the pipeline actually reads are enforced: a BMS {@code soce_pct} in 0–100 for
 * an OBD snapshot, a vendor {@code score_pct} for a partner score, dated service reads, and a
 * recall object with an optional {@code open} flag. Anything else is passed through untouched — the
 * payload is evidence, not a contract, and rejecting unknown fields would break partner
 * integrations.
 */
@Component
public class EvidencePayloadValidator {

  /**
   * @throws BadRequestException with one entry per invalid field
   */
  public void validate(EvidenceType type, JsonNode payload) {
    if (payload == null || payload.isNull()) {
      throw new BadRequestException(
          "payload is required", List.of(new FieldErrorItem(null, "payload", "is required")));
    }
    List<FieldErrorItem> errors = new ArrayList<>();
    switch (type) {
      case OBD_SNAPSHOT -> validateObd(payload, errors);
      case PARTNER_SCORE -> validatePartnerScore(payload, errors);
      case SERVICE_HISTORY -> validateServiceHistory(payload, errors);
      case RECALL -> validateRecall(payload, errors);
      case CHARGE_SESSIONS -> {
        // CSV path only; the service rejects CHARGE_SESSIONS on the JSON endpoint.
      }
    }
    if (!errors.isEmpty()) {
      throw new BadRequestException("Evidence payload is invalid", errors);
    }
  }

  private void validateObd(JsonNode payload, List<FieldErrorItem> errors) {
    if (!payload.isObject()) {
      errors.add(new FieldErrorItem(null, "payload", "must be a JSON object"));
      return;
    }
    requirePercentage(payload, "soce_pct", errors);
    JsonNode voltages = payload.get("cell_voltages_v");
    if (voltages != null && !voltages.isNull()) {
      if (!voltages.isArray()) {
        errors.add(new FieldErrorItem(null, "cell_voltages_v", "must be an array of volts"));
      } else {
        if (voltages.isEmpty()) {
          errors.add(new FieldErrorItem(null, "cell_voltages_v", "must not be empty"));
        }
        for (int i = 0; i < voltages.size(); i++) {
          JsonNode value = voltages.get(i);
          if (!value.isNumber() || value.asDouble() <= 0) {
            errors.add(
                new FieldErrorItem(
                    null, "cell_voltages_v[" + i + "]", "must be a positive voltage"));
          }
        }
      }
    }
    JsonNode packTemp = payload.get("pack_temp_c");
    if (packTemp != null && !packTemp.isNull() && !packTemp.isNumber()) {
      errors.add(new FieldErrorItem(null, "pack_temp_c", "must be a number"));
    }
  }

  private void validatePartnerScore(JsonNode payload, List<FieldErrorItem> errors) {
    if (!payload.isObject()) {
      errors.add(new FieldErrorItem(null, "payload", "must be a JSON object"));
      return;
    }
    requirePercentage(payload, "score_pct", errors);
    JsonNode vendor = payload.get("vendor");
    if (vendor != null && !vendor.isNull() && !vendor.isTextual()) {
      errors.add(new FieldErrorItem(null, "vendor", "must be a string"));
    }
  }

  private void validateServiceHistory(JsonNode payload, List<FieldErrorItem> errors) {
    JsonNode visits = payload.isArray() ? payload : payload.get("visits");
    if (visits == null || !visits.isArray()) {
      errors.add(
          new FieldErrorItem(
              null,
              "visits",
              "must be an array of service visits (or the payload itself is the array)"));
      return;
    }
    if (visits.isEmpty()) {
      errors.add(new FieldErrorItem(null, "visits", "must contain at least one visit"));
    }
    for (int i = 0; i < visits.size(); i++) {
      JsonNode visit = visits.get(i);
      String prefix = "visits[" + i + "]";
      if (!visit.isObject()) {
        errors.add(new FieldErrorItem(null, prefix, "must be an object"));
        continue;
      }
      JsonNode visitedAt = visit.get("visited_at");
      if (visitedAt == null || !visitedAt.isTextual()) {
        errors.add(new FieldErrorItem(null, prefix + ".visited_at", "is required (YYYY-MM-DD)"));
      } else {
        try {
          LocalDate.parse(visitedAt.asText());
        } catch (DateTimeParseException ex) {
          errors.add(
              new FieldErrorItem(null, prefix + ".visited_at", "must be an ISO date (YYYY-MM-DD)"));
        }
      }
      requirePercentage(visit, prefix + ".soce_pct", errors);
      JsonNode odometer = visit.get("odometer_miles");
      if (odometer == null || !odometer.isNumber() || odometer.asDouble() < 0) {
        errors.add(
            new FieldErrorItem(null, prefix + ".odometer_miles", "is required and must be >= 0"));
      }
    }
  }

  private void validateRecall(JsonNode payload, List<FieldErrorItem> errors) {
    if (!payload.isObject() || payload.isEmpty()) {
      errors.add(new FieldErrorItem(null, "payload", "must be a non-empty JSON object"));
      return;
    }
    JsonNode open = payload.get("open");
    if (open != null && !open.isNull() && !open.isBoolean()) {
      errors.add(new FieldErrorItem(null, "open", "must be a boolean"));
    }
  }

  private void requirePercentage(JsonNode object, String field, List<FieldErrorItem> errors) {
    JsonNode value = object.get(field);
    if (value == null || !value.isNumber()) {
      errors.add(new FieldErrorItem(null, field, "is required and must be a number"));
      return;
    }
    double number = value.asDouble();
    if (number < 0 || number > 100) {
      errors.add(new FieldErrorItem(null, field, "must be between 0 and 100"));
    }
  }
}
