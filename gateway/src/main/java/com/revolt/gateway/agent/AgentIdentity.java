package com.revolt.gateway.agent;

/**
 * Names the actor behind an agent tool call (CLAUDE.md §13 audit, §15 agent tools).
 *
 * <p>The gateway knows the service account by its email; the audit trail records {@code
 * agent:<name>} so a human appraisal ({@code appraiser@…}) is never confused with a machine one.
 * The name is the local part of the service-account email, e.g. {@code agent@revolt.local} → {@code
 * agent:agent} and {@code tekion-t1@revolt.local} → {@code agent:tekion-t1}.
 */
public final class AgentIdentity {

  private AgentIdentity() {}

  /** The audit actor for an authenticated service account. */
  public static String actor(String email) {
    if (email == null || email.isBlank()) {
      return "agent:unknown";
    }
    int at = email.indexOf('@');
    String name = at > 0 ? email.substring(0, at) : email;
    return "agent:" + name;
  }
}
