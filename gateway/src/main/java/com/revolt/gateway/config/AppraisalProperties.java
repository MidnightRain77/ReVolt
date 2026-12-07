package com.revolt.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Assumptions the gateway makes when it turns stored evidence into an ml-service request.
 *
 * <p>They live here, next to the other operator-visible settings, rather than as constants in the
 * service: CLAUDE.md §2.3 forbids magic numbers in code.
 *
 * @param defaultAvgParkedSoc average parked SoC when the dealer has no charging behaviour (the
 *     model feature the evidence cannot supply)
 * @param annualMilesFloor mileage floor used when a very young car would otherwise imply an
 *     implausible annual rate
 * @param annualMilesCap mileage cap for the same reason
 */
@ConfigurationProperties("revolt.appraisal")
public record AppraisalProperties(
    @DefaultValue("70") double defaultAvgParkedSoc,
    @DefaultValue("1000") double annualMilesFloor,
    @DefaultValue("50000") double annualMilesCap) {}
