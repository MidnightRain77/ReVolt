package com.revolt.gateway.adapters;

import com.revolt.gateway.config.CacheConfig;
import java.util.function.Supplier;
import org.springframework.cache.annotation.Cacheable;
import org.springframework.stereotype.Component;

/**
 * Redis-backed cache for reference lookups (CLAUDE.md §13: 24 h TTL).
 *
 * <p>Values are cached as JSON text rather than as typed objects: the serialized form is stable
 * across Jackson upgrades, and the adapters parse it into records themselves. The loader argument
 * is not part of the cache key, so a hit never calls it.
 */
@Component
public class ReferenceCache {

  @Cacheable(cacheNames = CacheConfig.VIN_DECODE_CACHE, key = "#key")
  public String vinDecode(String key, Supplier<String> loader) {
    return loader.get();
  }

  @Cacheable(cacheNames = CacheConfig.RECALL_CACHE, key = "#key")
  public String recalls(String key, Supplier<String> loader) {
    return loader.get();
  }

  @Cacheable(cacheNames = CacheConfig.COHORT_CACHE, key = "#key")
  public String cohort(String key, Supplier<String> loader) {
    return loader.get();
  }
}
