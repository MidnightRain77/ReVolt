package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Public customer offer links (CLAUDE.md §10, §13).
 *
 * @param ttl how long a link stays valid; seven days by default
 */
@ConfigurationProperties("revolt.customer-link")
public record CustomerLinkProperties(@DefaultValue("P7D") Duration ttl) {}
