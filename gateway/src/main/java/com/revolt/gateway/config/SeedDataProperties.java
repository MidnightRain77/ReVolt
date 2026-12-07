package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where the seed profile reads its fleet export from.
 *
 * @param file JSON produced by {@code scripts/export_seed.py} (300 synthetic vehicles, their
 *     evidence, and the four demo cars)
 * @param enabled seed once at startup (the compose stack sets {@code SEED_ON_BOOT=true})
 * @param exitAfterSeed stop the JVM once seeding finishes, for the {@code make seed} one-off run
 */
@ConfigurationProperties("revolt.seed-data")
public record SeedDataProperties(
    @DefaultValue("data/synthetic/seed.json") String file,
    @DefaultValue("false") boolean enabled,
    @DefaultValue("false") boolean exitAfterSeed) {}
