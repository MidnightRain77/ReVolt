package com.revolt.gateway.events;

import com.revolt.gateway.config.EventsProperties;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

/** Idempotency for the re-scorer: an event id is processed once per TTL (CLAUDE.md §10). */
public interface ProcessedEventStore {

  /**
   * @return true when this call claimed the id; false when it was already processed
   */
  boolean claim(UUID eventId);

  /** Redis SET NX with a 24 h TTL: shared by every gateway replica. */
  @Component
  @ConditionalOnProperty(
      name = "revolt.events.idempotency-store",
      havingValue = "redis",
      matchIfMissing = true)
  class RedisProcessedEventStore implements ProcessedEventStore {

    private static final String PREFIX = "revolt:event:";

    private final StringRedisTemplate redis;
    private final EventsProperties properties;

    public RedisProcessedEventStore(StringRedisTemplate redis, EventsProperties properties) {
      this.redis = redis;
      this.properties = properties;
    }

    @Override
    public boolean claim(UUID eventId) {
      Boolean first =
          redis.opsForValue().setIfAbsent(PREFIX + eventId, "1", properties.idempotencyTtl());
      return Boolean.TRUE.equals(first);
    }
  }

  /** Single-process fallback for tests and broker-less local runs. */
  @Component
  @ConditionalOnProperty(name = "revolt.events.idempotency-store", havingValue = "memory")
  class InMemoryProcessedEventStore implements ProcessedEventStore {

    private final Set<UUID> seen = ConcurrentHashMap.newKeySet();

    @Override
    public boolean claim(UUID eventId) {
      return seen.add(eventId);
    }
  }
}
