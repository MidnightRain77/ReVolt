package com.revolt.gateway.audit;

/** Actions worth an audit trail (CLAUDE.md §13). */
public enum AuditAction {
  LOGIN,
  LOGIN_FAILED,
  VEHICLE_CREATE,
  EVIDENCE_CREATE,
  APPRAISAL_CREATE,
  CERTIFICATE_ISSUE,
  CUSTOMER_LINK_CREATE,
  CUSTOMER_EVIDENCE_UPLOAD,
  ACQUISITION_LEAD_SENT,
  /** An explanation was generated; the audit details record whether the guardrail tripped. */
  EXPLAIN,
  /**
   * An orchestrator agent called one tool (CLAUDE.md §15). The actor is {@code agent:<name>} and
   * the details carry the tool, the VIN and the answer the tool gave.
   */
  AGENT_TOOL_INVOCATION
}
