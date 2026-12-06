package com.revolt.gateway.audit;

/** Actions worth an audit trail (CLAUDE.md §13). */
public enum AuditAction {
  LOGIN,
  LOGIN_FAILED,
  VEHICLE_CREATE,
  EVIDENCE_CREATE
}
