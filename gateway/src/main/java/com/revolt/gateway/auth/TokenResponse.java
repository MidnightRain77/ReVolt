package com.revolt.gateway.auth;

import io.swagger.v3.oas.annotations.media.Schema;

/**
 * A minted token pair.
 *
 * @param accessToken bearer token for {@code Authorization}, valid for {@code expiresInSeconds}
 * @param refreshToken 7-day token accepted only by {@code POST /api/auth/refresh}
 * @param expiresInSeconds access-token lifetime in seconds
 */
public record TokenResponse(
    @Schema(description = "Bearer token; send as `Authorization: Bearer <token>`.")
        String accessToken,
    @Schema(description = "Send to POST /api/auth/refresh to mint a new pair.") String refreshToken,
    @Schema(examples = "Bearer") String tokenType,
    long expiresInSeconds,
    UserSummary user) {}
