package com.revolt.gateway.user;

/** Roles from CLAUDE.md §6 / §13. Stored as the enum name in {@code app_user.role}. */
public enum Role {
  APPRAISER,
  MANAGER,
  ADMIN,
  /**
   * A machine account for an orchestrator agent (CLAUDE.md §15 Agent tools). It may only call
   * {@code /api/agent/**}: no vehicle, evidence, certificate or audit browsing.
   */
  AGENT;

  /** Spring Security authority name. */
  public String authority() {
    return "ROLE_" + name();
  }
}
