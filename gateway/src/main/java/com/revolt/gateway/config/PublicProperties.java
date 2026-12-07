package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Public web origin used to build customer offer links and certificate QR content.
 *
 * @param publicBaseUrl e.g. {@code http://localhost:5173}; QR content is {@code base + "/verify/" +
 *     id}
 */
@ConfigurationProperties("revolt")
public record PublicProperties(
    @DefaultValue("http://localhost:5173") String publicBaseUrl) {}
