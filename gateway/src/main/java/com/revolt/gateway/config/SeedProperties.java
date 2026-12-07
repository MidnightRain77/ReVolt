package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Initial users (CLAUDE.md §6 {@code user}, §13 roles).
 *
 * <p>Passwords arrive through the environment only — never from a committed file. A blank email or
 * password disables that user, so a production deployment can seed just the admin. The agent
 * account is the service account an orchestrator (MCP server, T1 Pro-style agent) logs in with; it
 * is a {@code Role.AGENT} user, so it can call {@code /api/agent/**} and nothing else.
 */
@ConfigurationProperties("revolt.seed")
public record SeedProperties(
    String adminEmail,
    String adminPassword,
    String managerEmail,
    String managerPassword,
    String appraiserEmail,
    String appraiserPassword,
    String agentEmail,
    String agentPassword) {}
