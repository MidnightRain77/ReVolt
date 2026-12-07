package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Battery Health Certificate signing (CLAUDE.md §13).
 *
 * @param hmacSecret shared secret for HMAC-SHA256; a value shorter than 32 bytes aborts startup
 */
@ConfigurationProperties("revolt.cert")
public record CertificateProperties(String hmacSecret) {}
