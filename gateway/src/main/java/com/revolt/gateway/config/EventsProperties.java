package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * The event-driven re-scoring loop (CLAUDE.md §4, §10).
 *
 * @param enabled when true, evidence is published to {@code battery.evidence} and consumed by the
 *     {@code revolt-rescorer} group; when false the same re-score runs synchronously
 * @param consumerGroup the Kafka consumer group that owns the re-scoring work
 * @param idempotencyStore {@code redis} (SET NX, 24 h TTL) or {@code memory} for tests
 * @param idempotencyTtl how long a processed {@code event_id} is remembered
 * @param awaitTimeout how long a caller (the customer page) waits for the re-score result
 * @param simHorizonYears how far ahead a DEMO_MODE service visit generates the next reading
 */
@ConfigurationProperties("revolt.events")
public record EventsProperties(
    @DefaultValue("false") boolean enabled,
    @DefaultValue("revolt-rescorer") String consumerGroup,
    @DefaultValue("redis") String idempotencyStore,
    @DefaultValue("PT24H") Duration idempotencyTtl,
    @DefaultValue("PT8S") Duration awaitTimeout,
    @DefaultValue("0.5") double simHorizonYears) {}
