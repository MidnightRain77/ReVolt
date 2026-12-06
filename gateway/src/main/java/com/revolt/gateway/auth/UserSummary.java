package com.revolt.gateway.auth;

import java.util.UUID;

/** The authenticated operator, safe to return to the browser (never the password hash). */
public record UserSummary(UUID id, String email, String role) {}
