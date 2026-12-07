package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Per-client token buckets (CLAUDE.md §13: rate limiting on public endpoints).
 *
 * <p>Each bucket refills greedily to its capacity once per {@code window}; clients are identified
 * by remote address.
 *
 * @param loginCapacity requests per window allowed on {@code POST /api/auth/login}
 * @param publicCapacity requests per window allowed on {@code /api/public/**}
 * @param copilotCapacity requests per window allowed on {@code POST /api/copilot/chat}
 * @param agentCapacity requests per window allowed on {@code /api/agent/**} (one orchestrator may
 *     fan out over a whole inventory, so this is looser than the copilot's)
 */
@ConfigurationProperties("revolt.rate-limit")
public record RateLimitProperties(
    @DefaultValue("10") int loginCapacity,
    @DefaultValue("60") int publicCapacity,
    @DefaultValue("20") int copilotCapacity,
    @DefaultValue("120") int agentCapacity,
    @DefaultValue("PT1M") Duration window) {}
