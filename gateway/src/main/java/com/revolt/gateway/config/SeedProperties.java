package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Initial users (CLAUDE.md §6 {@code user}, §13 roles).
 *
 * <p>Passwords arrive through the environment only — never from a committed file. A blank email or
 * password disables that user, so a production deployment can seed just the admin.
 */
@ConfigurationProperties("revolt.seed")
public record SeedProperties(
    String adminEmail,
    String adminPassword,
    String managerEmail,
    String managerPassword,
    String appraiserEmail,
    String appraiserPassword) {}
