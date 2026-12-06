package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Demo-mode flag.
 *
 * @param demoMode when true the stack seeds the synthetic demo cars; demo controls are ADMIN-only
 *     and clearly labelled as synthetic
 */
@ConfigurationProperties("revolt")
public record DemoProperties(boolean demoMode) {}
