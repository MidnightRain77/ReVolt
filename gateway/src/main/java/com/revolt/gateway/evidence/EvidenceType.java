package com.revolt.gateway.evidence;

/**
 * Evidence kinds stored by the gateway (CLAUDE.md §6 {@code evidence.type}).
 *
 * <p>Each kind maps to exactly one tier: an OBD read and a vendor score are measured (A), charging
 * sessions are observed (B), service history and recalls are history (C). The prior (D) is computed
 * by the ml-service and is never uploaded.
 */
public enum EvidenceType {
  OBD_SNAPSHOT(EvidenceTier.A),
  PARTNER_SCORE(EvidenceTier.A),
  CHARGE_SESSIONS(EvidenceTier.B),
  SERVICE_HISTORY(EvidenceTier.C),
  RECALL(EvidenceTier.C);

  private final EvidenceTier tier;

  EvidenceType(EvidenceTier tier) {
    this.tier = tier;
  }

  public EvidenceTier tier() {
    return tier;
  }
}
