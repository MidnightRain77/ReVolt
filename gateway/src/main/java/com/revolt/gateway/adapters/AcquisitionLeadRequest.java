package com.revolt.gateway.adapters;

import java.time.Instant;

/**
 * The acquisition-signal lead the gateway sends to the MOCK Vehicle Acquisition AI (CLAUDE.md
 * §7.6 Path B, §10).
 *
 * @param signal why the car is being offered, e.g. {@code LEASE_END} or {@code AGEING_OUTLIER}
 */
public record AcquisitionLeadRequest(
    String vin,
    String appraisalId,
    String route,
    double sohMean,
    double lcb,
    double offerUsd,
    Integer leaseEndMonths,
    String signal,
    boolean synthetic,
    String source,
    Instant createdAt) {}
