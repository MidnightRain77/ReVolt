package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * JWT settings (CLAUDE.md §13).
 *
 * <p>Access tokens live 15 minutes, refresh tokens 7 days. The secret is read from {@code
 * JWT_SECRET}; it has no usable default, and {@code JwtService} refuses to start when it is shorter
 * than 32 bytes.
 */
@ConfigurationProperties("revolt.jwt")
public record JwtProperties(
    String secret, String issuer, Duration accessTtl, Duration refreshTtl) {}
