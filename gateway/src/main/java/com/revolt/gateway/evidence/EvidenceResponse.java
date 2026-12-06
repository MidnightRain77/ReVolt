package com.revolt.gateway.evidence;

import java.time.Instant;
import java.util.UUID;

/**
 * A stored evidence record.
 *
 * @param rowCount number of charging sessions accepted, for a CSV upload; {@code null} otherwise
 */
public record EvidenceResponse(
    UUID id,
    String vin,
    EvidenceType type,
    EvidenceTier tier,
    String sourceLabel,
    Instant capturedAt,
    Integer rowCount) {}
