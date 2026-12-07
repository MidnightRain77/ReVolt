package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Connection to the stateless ml-service (CLAUDE.md §4, §10).
 *
 * @param baseUrl e.g. {@code http://ml-service:8001}
 * @param timeout per-attempt timeout; the appraisal flow budgets 2 s
 * @param retries extra attempts after a transport or 5xx failure (1 = one retry)
 */
@ConfigurationProperties("revolt.ml")
public record MlProperties(
    @DefaultValue("http://localhost:8001") String baseUrl,
    @DefaultValue("PT2S") Duration timeout,
    @DefaultValue("1") int retries) {}
