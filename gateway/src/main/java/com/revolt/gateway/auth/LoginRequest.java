package com.revolt.gateway.auth;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** Credentials for {@code POST /api/auth/login}. */
public record LoginRequest(
    @NotBlank @Email @Size(max = 320) @Schema(examples = "appraiser@revolt.local") String email,
    @NotBlank @Size(min = 8, max = 128) @Schema(examples = "demo-password") String password) {}
