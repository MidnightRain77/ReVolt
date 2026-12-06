package com.revolt.gateway.common;

import jakarta.servlet.http.HttpServletRequest;

/** Resolves the client address used for rate-limit buckets and audit details. */
public final class ClientAddress {

  private ClientAddress() {}

  /**
   * Returns the first {@code X-Forwarded-For} hop when a trusted proxy set it, else the socket
   * address. Behind the Caddy reverse proxy (CLAUDE.md §15) this is the customer's address.
   */
  public static String of(HttpServletRequest request) {
    String forwarded = request.getHeader("X-Forwarded-For");
    if (forwarded != null && !forwarded.isBlank()) {
      return forwarded.split(",")[0].trim();
    }
    return request.getRemoteAddr();
  }
}
