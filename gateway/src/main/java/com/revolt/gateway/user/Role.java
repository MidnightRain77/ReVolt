package com.revolt.gateway.user;

/** Roles from CLAUDE.md §6 / §13. Stored as the enum name in {@code app_user.role}. */
public enum Role {
  APPRAISER,
  MANAGER,
  ADMIN;

  /** Spring Security authority name. */
  public String authority() {
    return "ROLE_" + name();
  }
}
