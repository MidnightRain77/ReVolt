package com.revolt.gateway.events;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.evidence.EvidencePayloadValidator;
import com.revolt.gateway.evidence.EvidenceService;
import com.revolt.gateway.evidence.EvidenceType;
import java.time.Instant;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

/**
 * The {@code revolt-rescorer} consumer (CLAUDE.md §10).
 *
 * <p>Events published by this gateway already reference a stored evidence row; an event from an
 * external producer (the Python simulator, or a test) carries the payload itself, so it is stored
 * here before the re-score. Deduplication happens inside {@link RescoringService}.
 */
@Component
@ConditionalOnProperty(name = "revolt.events.enabled", havingValue = "true")
public class EvidenceEventConsumer {

  private static final Logger log = LoggerFactory.getLogger(EvidenceEventConsumer.class);

  private final ObjectMapper objectMapper;
  private final RescoringService rescoring;
  private final EvidenceService evidence;
  private final EvidencePayloadValidator payloadValidator;

  public EvidenceEventConsumer(
      ObjectMapper objectMapper,
      RescoringService rescoring,
      EvidenceService evidence,
      EvidencePayloadValidator payloadValidator) {
    this.objectMapper = objectMapper;
    this.rescoring = rescoring;
    this.evidence = evidence;
    this.payloadValidator = payloadValidator;
  }

  @KafkaListener(
      topics = EventTopics.EVIDENCE,
      groupId = "${revolt.events.consumer-group:revolt-rescorer}")
  public void onEvidence(String value) {
    EventEnvelope envelope;
    try {
      envelope = objectMapper.readValue(value, EventEnvelope.class);
    } catch (Exception ex) {
      log.warn("Discarding unreadable evidence event: {}", ex.toString());
      return;
    }
    if (envelope.schemaVersion() != EventEnvelope.SCHEMA_VERSION
        || envelope.eventId() == null
        || envelope.vin() == null
        || envelope.payload() == null) {
      log.warn("Discarding evidence event with an unsupported shape: {}", value);
      return;
    }
    // Claim before storing: a redelivery of the same event_id must not write a second evidence row.
    if (!rescoring.claim(envelope)) {
      return;
    }
    JsonNode payload = envelope.payload();
    if (!payload.path("evidence_id").isTextual() && !store(envelope, payload)) {
      return;
    }
    rescoring.rescoreClaimed(envelope);
  }

  /**
   * @return true when the producer-supplied payload was accepted and stored
   */
  private boolean store(EventEnvelope envelope, JsonNode body) {
    String typeName = body.path("evidence_type").asText("");
    EvidenceType type;
    try {
      type = EvidenceType.valueOf(typeName);
    } catch (IllegalArgumentException ex) {
      log.warn("Discarding evidence event with unknown type {}: {}", typeName, envelope.eventId());
      return false;
    }
    JsonNode evidencePayload = body.path("payload");
    payloadValidator.validate(type, evidencePayload);
    Instant capturedAt = Instant.now();
    JsonNode captured = body.path("captured_at");
    if (captured.isTextual()) {
      try {
        capturedAt = Instant.parse(captured.asText());
      } catch (java.time.format.DateTimeParseException ignored) {
        // keep now
      }
    }
    evidence.storeExternal(
        envelope.vin(), type, evidencePayload, envelope.source(), capturedAt, "events");
    return true;
  }
}
