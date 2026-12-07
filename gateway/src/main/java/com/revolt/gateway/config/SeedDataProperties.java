package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where the seed profile reads its fleet export from.
 *
 * @param file JSON produced by {@code scripts/export_seed.py} (300 synthetic vehicles, their
 *     evidence, and the four demo cars)
 */
@ConfigurationProperties("revolt.seed-data")
public record SeedDataProperties(
    @DefaultValue("data/synthetic/seed.json") String file) {}
