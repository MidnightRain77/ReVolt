package com.revolt.gateway.events;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.alert.Alert;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.alert.AlertType;
import com.revolt.gateway.appraisal.AppraisalService;
import com.revolt.gateway.appraisal.AppraisalView;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

/**
 * The happy path of the event loop (CLAUDE.md §4, §10): one evidence event in, one appraisal plus
 * zero or more alert events out.
 *
 * <p>Idempotency is enforced by {@link ProcessedEventStore} before any work happens, so a
 * redelivered event is a no-op. Both the Kafka consumer and the synchronous fallback call {@link
 * #rescore(EventEnvelope)}, which is why the two modes produce identical appraisals.
 */
@Service
public class RescoringService {

  private static final Logger log = LoggerFactory.getLogger(RescoringService.class);

  private final AppraisalService appraisals;
  private final AlertRepository alerts;
  private final EventBus bus;
  private final ObjectMapper objectMapper;
  private final ProcessedEventStore processedEvents;
  private final ScoreAwaiter awaiters;

  public RescoringService(
      AppraisalService appraisals,
      AlertRepository alerts,
      EventBus bus,
      ObjectMapper objectMapper,
      ProcessedEventStore processedEvents,
      ScoreAwaiter awaiters) {
    this.appraisals = appraisals;
    this.alerts = alerts;
    this.bus = bus;
    this.objectMapper = objectMapper;
    this.processedEvents = processedEvents;
    this.awaiters = awaiters;
  }

  /**
   * Processes one evidence event. Returns the new appraisal, or {@code null} when the event was a
   * duplicate or the re-score failed (the caller only needs the result for the customer page).
   */
  public AppraisalView rescore(EventEnvelope evidence) {
    if (!claim(evidence)) {
      return null;
    }
    return rescoreClaimed(evidence);
  }

  /**
   * Claims the event id so a redelivery is a no-op. Callers that must do work before the re-score
   * (storing a producer-supplied payload) claim first, then call {@link #rescoreClaimed}.
   */
  public boolean claim(EventEnvelope evidence) {
    boolean first = processedEvents.claim(evidence.eventId());
    if (!first) {
      log.info("Skipping duplicate evidence event {} for {}", evidence.eventId(), evidence.vin());
    }
    return first;
  }

  /** Re-scores an event whose id has already been claimed by {@link #claim}. */
  public AppraisalView rescoreClaimed(EventEnvelope evidence) {
    String vin = evidence.vin();
    UUID correlation = correlationId(evidence);
    Set<UUID> before = alertIds(vin);

    AppraisalView view;
    try {
      view = appraisals.appraise(vin, "events");
    } catch (RuntimeException ex) {
      log.warn("Re-score failed for {} (event {}): {}", vin, evidence.eventId(), ex.toString());
      return null;
    }

    EventEnvelope scored = scored(evidence, view, correlation);
    awaiters.complete(correlation, view);
    bus.broadcast(scored);
    bus.send(EventTopics.SCORED, scored);

    List<Alert> raised =
        alerts.findByVehicleVinOrderByCreatedAtDesc(vin).stream()
            .filter(alert -> !before.contains(alert.getId()))
            .toList();
    for (Alert alert : raised) {
      EventEnvelope envelope = alertEvent(evidence, alert, correlation);
      bus.broadcast(envelope);
      bus.send(EventTopics.ALERTS, envelope);
    }
    return view;
  }

  /** Synchronous mode must never fail an evidence write because the re-score did. */
  public void rescoreSafely(EventEnvelope evidence) {
    try {
      rescore(evidence);
    } catch (RuntimeException ex) {
      log.warn(
          "Synchronous re-score failed for {} (event {}): {}",
          evidence.vin(),
          evidence.eventId(),
          ex.toString());
    }
  }

  /** The next plausible OBD reading for a vehicle, from the simulator behind the ml-service. */
  public EventEnvelope alertEvent(EventEnvelope evidence, Alert alert, UUID correlation) {
    ObjectNode payload = objectMapper.createObjectNode();
    payload.put("correlation_id", correlation.toString());
    payload.put("alert_id", alert.getId().toString());
    payload.put("alert_type", alert.getType().name());
    JsonNode stored = alert.getPayload();
    if (stored != null) {
      if (stored.path("message").isTextual()) {
        payload.put("message", stored.path("message").asText());
      }
      if (stored.path("value").isNumber()) {
        payload.put("value", stored.path("value").asDouble());
      }
    }
    if (alert.getType() == AlertType.WARRANTY_WINDOW) {
      payload.put("suggested_action", "Book a battery inspection at the next service visit");
    }
    return new EventEnvelope(
        UUID.randomUUID(),
        EventEnvelope.ALERT_RAISED,
        evidence.vin(),
        Instant.now(),
        "rescorer",
        payload,
        EventEnvelope.SCHEMA_VERSION);
  }

  private EventEnvelope scored(EventEnvelope evidence, AppraisalView view, UUID correlation) {
    ObjectNode payload = objectMapper.createObjectNode();
    payload.put("correlation_id", correlation.toString());
    payload.put("appraisal_id", view.id().toString());
    payload.put("soh_mean", view.sohMean().doubleValue());
    payload.put("sigma", view.sohSigma().doubleValue());
    payload.put("ci_low", view.ciLow().doubleValue());
    payload.put("ci_high", view.ciHigh().doubleValue());
    payload.put("lcb", view.lcb().doubleValue());
    payload.put("route", view.route());
    ArrayNode flags = payload.putArray("flags");
    view.flags().forEach(flags::add);
    Set<String> newAlertKinds = new HashSet<>();
    alerts.findByVehicleVinOrderByCreatedAtDesc(evidence.vin()).stream()
        .filter(alert -> alert.getCreatedAt().isAfter(view.createdAt()))
        .forEach(alert -> newAlertKinds.add(alert.getType().name()));
    payload.put(
        "acquisition_lead_sent", newAlertKinds.contains(AlertType.ACQUISITION_SIGNAL.name()));
    return new EventEnvelope(
        UUID.randomUUID(),
        EventEnvelope.VEHICLE_RESCORED,
        evidence.vin(),
        Instant.now(),
        "rescorer",
        payload,
        EventEnvelope.SCHEMA_VERSION);
  }

  private Set<UUID> alertIds(String vin) {
    Set<UUID> ids = new HashSet<>();
    for (Alert alert : alerts.findByVehicleVinOrderByCreatedAtDesc(vin)) {
      if (alert.getStatus() == AlertStatus.OPEN) {
        ids.add(alert.getId());
      }
    }
    return ids;
  }

  private static UUID correlationId(EventEnvelope evidence) {
    JsonNode value = evidence.payload() == null ? null : evidence.payload().get("correlation_id");
    if (value != null && value.isTextual()) {
      try {
        return UUID.fromString(value.asText());
      } catch (IllegalArgumentException ignored) {
        // fall through to the event id
      }
    }
    return evidence.eventId();
  }
}
