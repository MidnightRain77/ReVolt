package com.revolt.gateway.config;

import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Browser-facing security settings.
 *
 * @param corsAllowedOrigins exact origins allowed to call {@code /api/**} (never {@code *}: the API
 *     uses bearer tokens and the customer links are secrets)
 */
@ConfigurationProperties("revolt.security")
public record SecurityProperties(
    @DefaultValue("http://localhost:5173") List<String> corsAllowedOrigins) {}
