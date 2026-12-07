package com.revolt.gateway.config;

import java.time.Duration;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.cache.Cache;
import org.springframework.cache.annotation.EnableCaching;
import org.springframework.cache.interceptor.CacheErrorHandler;
import org.springframework.cache.interceptor.CachingConfigurer;
import org.springframework.cache.interceptor.SimpleCacheErrorHandler;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.cache.RedisCacheConfiguration;
import org.springframework.data.redis.cache.RedisCacheManager;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.serializer.GenericJackson2JsonRedisSerializer;
import org.springframework.data.redis.serializer.RedisSerializationContext.SerializationPair;
import org.springframework.data.redis.serializer.StringRedisSerializer;

/**
 * Caching (CLAUDE.md §13: Redis for cohort statistics and reference lookups).
 *
 * <p>Two caches, both 24 h: NHTSA VIN decodes and recalls, which change rarely, and cohort
 * SoH references, which are fixed by the loaded model bundle. Tests run with
 * {@code spring.cache.type=simple}, so this bean is only created for Redis.
 *
 * <p>A cache failure must never fail an appraisal: {@link LenientCacheErrorHandler} logs and
 * treats the entry as a miss.
 */
@Configuration
@EnableCaching
public class CacheConfig implements CachingConfigurer {

  public static final String VIN_DECODE_CACHE = "vin-decode";
  public static final String RECALL_CACHE = "recalls";
  public static final String COHORT_CACHE = "cohort-ref";

  private static final Logger log = LoggerFactory.getLogger(CacheConfig.class);

  @Bean
  @ConditionalOnProperty(name = "spring.cache.type", havingValue = "redis", matchIfMissing = true)
  public RedisCacheManager cacheManager(RedisConnectionFactory connectionFactory) {
    RedisCacheConfiguration defaults =
        RedisCacheConfiguration.defaultCacheConfig()
            .entryTtl(Duration.ofHours(24))
            .disableCachingNullValues()
            .serializeKeysWith(
                SerializationPair.fromSerializer(new StringRedisSerializer()))
            .serializeValuesWith(
                SerializationPair.fromSerializer(new GenericJackson2JsonRedisSerializer()));

    return RedisCacheManager.builder(connectionFactory)
        .cacheDefaults(defaults)
        .withInitialCacheConfigurations(
            Map.of(
                VIN_DECODE_CACHE, defaults,
                RECALL_CACHE, defaults,
                COHORT_CACHE, defaults))
        .build();
  }

  @Override
  public CacheErrorHandler errorHandler() {
    return new LenientCacheErrorHandler();
  }

  /** Logs cache failures and pretends they were misses, so Redis is never on the critical path. */
  static class LenientCacheErrorHandler extends SimpleCacheErrorHandler {

    @Override
    public void handleCacheGetError(RuntimeException exception, Cache cache, Object key) {
      log.warn("Cache {} get failed for {}: {}", cache.getName(), key, exception.getMessage());
    }

    @Override
    public void handleCachePutError(RuntimeException exception, Cache cache, Object key, Object value) {
      log.warn("Cache {} put failed for {}: {}", cache.getName(), key, exception.getMessage());
    }

    @Override
    public void handleCacheEvictError(RuntimeException exception, Cache cache, Object key) {
      log.warn("Cache {} evict failed for {}: {}", cache.getName(), key, exception.getMessage());
    }

    @Override
    public void handleCacheClearError(RuntimeException exception, Cache cache) {
      log.warn("Cache {} clear failed: {}", cache.getName(), exception.getMessage());
    }
  }
}
