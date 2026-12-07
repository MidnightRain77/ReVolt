package com.revolt.gateway.servicevisit;

import com.revolt.gateway.evidence.EvidenceResponse;

/**
 * The accepted service visit.
 *
 * @param simulated true when the reading came from the DEMO_MODE simulator rather than the body
 * @param socePct the reading that was stored
 * @param eventId the evidence event that will drive the re-score and the SSE feed
 */
public record ServiceVisitResponse(
    EvidenceResponse evidence, boolean simulated, double socePct, java.util.UUID eventId) {}
