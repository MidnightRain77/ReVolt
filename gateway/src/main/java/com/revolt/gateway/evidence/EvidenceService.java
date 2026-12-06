package com.revolt.gateway.evidence;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.ApiException;
import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import java.io.IOException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeParseException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

/**
 * Evidence intake (CLAUDE.md §10: {@code POST /vehicles/{vin}/evidence}).
 *
 * <p>Two shapes, one store: JSON for OBD snapshots, partner scores, service history and recalls; a
 * CSV for charging sessions, which need row-level validation. Every accepted upload is stored
 * verbatim as JSONB and written to the audit trail with the actor and the tier it contributes.
 */
@Service
public class EvidenceService {

  public static final long MAX_UPLOAD_BYTES = 2L * 1024 * 1024;
  private static final String DEFAULT_SOURCE_LABEL = "dealer upload";

  private final EvidenceRepository evidence;
  private final VehicleService vehicles;
  private final AuditService auditService;
  private final ChargeSessionsCsvParser csvParser;
  private final EvidencePayloadValidator payloadValidator;
  private final ObjectMapper objectMapper;

  public EvidenceService(
      EvidenceRepository evidence,
      VehicleService vehicles,
      AuditService auditService,
      ChargeSessionsCsvParser csvParser,
      EvidencePayloadValidator payloadValidator,
      ObjectMapper objectMapper) {
    this.evidence = evidence;
    this.vehicles = vehicles;
    this.auditService = auditService;
    this.csvParser = csvParser;
    this.payloadValidator = payloadValidator;
    this.objectMapper = objectMapper;
  }

  @Transactional
  public EvidenceResponse createJson(String vin, EvidenceCreateRequest request, String actor) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    if (request.type() == EvidenceType.CHARGE_SESSIONS) {
      throw new BadRequestException(
          "Charging sessions must be uploaded as multipart/form-data CSV with the columns "
              + String.join(",", ChargeSessionsCsvParser.COLUMNS));
    }
    payloadValidator.validate(request.type(), request.payload());

    Instant capturedAt = request.capturedAt() == null ? Instant.now() : request.capturedAt();
    Evidence saved =
        persist(
            vehicle,
            request.type(),
            request.payload(),
            label(request.sourceLabel()),
            capturedAt,
            actor,
            null);
    return response(saved, null);
  }

  @Transactional
  public EvidenceResponse createChargeSessionsCsv(
      String vin, MultipartFile file, String sourceLabel, String capturedAtParam, String actor) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    if (file == null || file.isEmpty()) {
      throw new BadRequestException(
          "A CSV file is required in the 'file' form part",
          List.of(new com.revolt.gateway.common.FieldErrorItem(null, "file", "is required")));
    }
    if (file.getSize() > MAX_UPLOAD_BYTES) {
      throw new ApiException(
          HttpStatus.PAYLOAD_TOO_LARGE,
          "PAYLOAD_TOO_LARGE",
          "Charging-session CSV exceeds the 2 MB limit");
    }

    List<ChargeSessionRecord> sessions;
    try {
      sessions = csvParser.parse(file.getBytes());
    } catch (IOException ex) {
      throw new BadRequestException("Could not read the uploaded CSV file");
    }

    ObjectNode payload = objectMapper.createObjectNode();
    ArrayNode rows = payload.putArray("sessions");
    for (ChargeSessionRecord session : sessions) {
      ObjectNode row = rows.addObject();
      row.put("session_id", session.sessionId());
      row.put("started_at", session.startedAt().toString());
      row.put("soc_start", session.socStart());
      row.put("soc_end", session.socEnd());
      row.put("delta_soc_pct", session.deltaSocPct());
      row.put("kwh_grid", session.kwhGrid());
      row.put("charger_type", session.chargerType());
      if (session.ambientC() != null) {
        row.put("ambient_c", session.ambientC());
      }
    }
    payload.put("row_count", sessions.size());

    Instant capturedAt = parseCapturedAt(capturedAtParam);
    Evidence saved =
        persist(
            vehicle,
            EvidenceType.CHARGE_SESSIONS,
            payload,
            label(sourceLabel),
            capturedAt,
            actor,
            sessions.size());
    return response(saved, sessions.size());
  }

  private Evidence persist(
      Vehicle vehicle,
      EvidenceType type,
      com.fasterxml.jackson.databind.JsonNode payload,
      String sourceLabel,
      Instant capturedAt,
      String actor,
      Integer rowCount) {
    Evidence record = new Evidence();
    record.setVehicle(vehicle);
    record.setType(type);
    record.setTier(type.tier());
    record.setPayload(payload);
    record.setSourceLabel(sourceLabel);
    record.setCapturedAt(capturedAt);
    record.setCreatedBy(actor);
    evidence.save(record);

    Map<String, Object> details = new LinkedHashMap<>();
    details.put("vin", vehicle.getVin());
    details.put("type", type.name());
    details.put("tier", type.tier().name());
    details.put("sourceLabel", sourceLabel);
    details.put("capturedAt", capturedAt.toString());
    if (rowCount != null) {
      details.put("rowCount", rowCount);
    }
    auditService.record(
        actor, AuditAction.EVIDENCE_CREATE, "EVIDENCE", record.getId().toString(), details);

    return record;
  }

  private static EvidenceResponse response(Evidence record, Integer rowCount) {
    return new EvidenceResponse(
        record.getId(),
        record.getVehicle().getVin(),
        record.getType(),
        record.getTier(),
        record.getSourceLabel(),
        record.getCapturedAt(),
        rowCount);
  }

  private static String label(String sourceLabel) {
    return sourceLabel == null || sourceLabel.isBlank() ? DEFAULT_SOURCE_LABEL : sourceLabel.trim();
  }

  private static Instant parseCapturedAt(String raw) {
    if (raw == null || raw.isBlank()) {
      return Instant.now();
    }
    try {
      return Instant.parse(raw.trim());
    } catch (DateTimeParseException ignored) {
      try {
        return LocalDate.parse(raw.trim()).atStartOfDay(ZoneOffset.UTC).toInstant();
      } catch (DateTimeParseException ex) {
        throw new BadRequestException(
            "captured_at must be an ISO-8601 instant or date (for example 2026-11-18)");
      }
    }
  }
}
