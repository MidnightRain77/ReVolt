package com.revolt.gateway.evidence;

import java.time.Instant;
import java.util.UUID;

/**
 * A stored evidence record.
 *
 * @param rowCount number of charging sessions accepted, for a CSV upload; {@code null} otherwise
 * @param eventId the {@code battery.evidence} event this upload published (null when there is no
 *     event bus, e.g. in a bare unit test)
 */
public record EvidenceResponse(
    UUID id,
    String vin,
    EvidenceType type,
    EvidenceTier tier,
    String sourceLabel,
    Instant capturedAt,
    Integer rowCount,
    UUID eventId) {}
