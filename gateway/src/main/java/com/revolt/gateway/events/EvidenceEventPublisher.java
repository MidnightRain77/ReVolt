package com.revolt.gateway.events;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.config.EventsProperties;
import java.time.Instant;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Publishes one {@code battery.evidence} envelope per accepted piece of evidence (CLAUDE.md §10).
 *
 * <p>Delivery happens after the surrounding transaction commits, so a consumer never reads an
 * evidence row that is not visible yet. With {@code EVENTS_ENABLED=false} the same envelope goes
 * straight to {@link RescoringService}, which is exactly what the consumer would have done.
 */
@Service
public class EvidenceEventPublisher {

  private static final Logger log = LoggerFactory.getLogger(EvidenceEventPublisher.class);

  private final EventBus bus;
  private final EventsProperties properties;
  private final RescoringService rescoring;
  private final ObjectMapper objectMapper;

  /**
   * The synchronous re-score must run in its own transaction: it is triggered from after-commit,
   * where the evidence transaction is complete, and the appraisal writes need a live transaction.
   */
  private final TransactionTemplate requiresNew;

  public EvidenceEventPublisher(
      EventBus bus,
      EventsProperties properties,
      RescoringService rescoring,
      ObjectMapper objectMapper,
      PlatformTransactionManager transactionManager) {
    this.bus = bus;
    this.properties = properties;
    this.rescoring = rescoring;
    this.objectMapper = objectMapper;
    this.requiresNew = new TransactionTemplate(transactionManager);
    this.requiresNew.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRES_NEW);
  }

  /**
   * Builds the evidence envelope and schedules delivery.
   *
   * @param evidenceId the stored row, or {@code null} when a producer sent the payload directly
   * @return the correlation id (also the evidence event id)
   */
  public UUID publishEvidence(
      String vin,
      String source,
      String evidenceType,
      String tier,
      UUID evidenceId,
      JsonNode payload,
      Instant capturedAt,
      String actor) {
    UUID correlation = UUID.randomUUID();
    ObjectNode body = objectMapper.createObjectNode();
    body.put("correlation_id", correlation.toString());
    if (evidenceId != null) {
      body.put("evidence_id", evidenceId.toString());
    }
    body.put("evidence_type", evidenceType);
    body.put("tier", tier);
    body.put("captured_at", capturedAt.toString());
    if (actor != null) {
      body.put("actor", actor);
    }
    body.set("payload", payload == null ? objectMapper.createObjectNode() : payload);

    EventEnvelope envelope =
        new EventEnvelope(
            correlation,
            EventEnvelope.EVIDENCE_ADDED,
            vin,
            Instant.now(),
            source,
            body,
            EventEnvelope.SCHEMA_VERSION);

    Runnable deliver =
        () -> {
          bus.broadcast(envelope);
          if (properties.enabled()) {
            bus.send(EventTopics.EVIDENCE, envelope);
          } else {
            try {
              requiresNew.executeWithoutResult(status -> rescoring.rescoreSafely(envelope));
            } catch (RuntimeException ex) {
              // A failed re-score must never turn an accepted evidence upload into a 500.
              log.warn(
                  "Synchronous re-score transaction failed for {}: {}",
                  envelope.vin(),
                  ex.toString());
            }
          }
        };
    if (TransactionSynchronizationManager.isSynchronizationActive()) {
      TransactionSynchronizationManager.registerSynchronization(
          new TransactionSynchronization() {
            @Override
            public void afterCommit() {
              deliver.run();
            }
          });
    } else {
      deliver.run();
    }
    return correlation;
  }

  public boolean eventsEnabled() {
    return properties.enabled();
  }
}
