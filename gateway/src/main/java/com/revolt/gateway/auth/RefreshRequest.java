package com.revolt.gateway.auth;

import jakarta.validation.constraints.NotBlank;

/** A refresh token previously issued by login (or a previous refresh). */
public record RefreshRequest(@NotBlank String refreshToken) {}
