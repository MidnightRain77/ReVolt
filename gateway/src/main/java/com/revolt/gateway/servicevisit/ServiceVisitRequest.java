package com.revolt.gateway.servicevisit;

import java.time.Instant;
import java.util.List;

/**
 * An OBD reading taken at the service lane (CLAUDE.md §10 service visits).
 *
 * <p>Every field is optional: with DEMO_MODE on, an empty body asks the simulator for the next
 * plausible reading from the vehicle's timeline.
 */
public record ServiceVisitRequest(
    Double socePct, List<Double> cellVoltagesV, Double packTempC, Instant capturedAt) {}
