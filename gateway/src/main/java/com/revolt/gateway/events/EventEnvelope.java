package com.revolt.gateway.events;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.JsonNode;
import java.time.Instant;
import java.util.UUID;

/**
 * The one event shape on every topic (CLAUDE.md §10).
 *
 * <p>Topics are keyed by VIN, so all events for one vehicle stay ordered. {@code schema_version}
 * lets a consumer reject or migrate a future producer instead of silently misreading it.
 * Correlation ids live inside {@code payload} (the envelope shape is fixed by the spec).
 */
public record EventEnvelope(
    @JsonProperty("event_id") UUID eventId,
    String type,
    String vin,
    @JsonProperty("occurred_at") Instant occurredAt,
    String source,
    JsonNode payload,
    @JsonProperty("schema_version") int schemaVersion) {

  public static final int SCHEMA_VERSION = 1;

  public static final String EVIDENCE_ADDED = "EVIDENCE_ADDED";
  public static final String VEHICLE_RESCORED = "VEHICLE_RESCORED";
  public static final String ALERT_RAISED = "ALERT_RAISED";
}
