package com.revolt.gateway.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Tekion / government integrations (CLAUDE.md §10). Every adapter is an interface with a mock and a
 * "real" implementation; the mode selects which bean is created.
 *
 * @param vauto {@code mock} (the ml-service formula) or {@code real} (not available; fail-closed)
 * @param dms {@code mock} (seeded repair orders) or {@code real} (not available)
 * @param acquisition {@code mock} (POST to the local receiver) or {@code real} (not available)
 * @param acquisitionWebhookUrl receiver the mock acquisition adapter posts leads to
 */
@ConfigurationProperties("revolt.adapters")
public record AdapterProperties(
    @DefaultValue("mock") String vauto,
    @DefaultValue("mock") String dms,
    @DefaultValue("mock") String acquisition,
    @DefaultValue("http://localhost:8080/api/mock/vehicle-acquisition/leads")
        String acquisitionWebhookUrl,
    Nhtsa nhtsa) {

  /**
   * NHTSA access. {@code enabled=false} keeps the demo fully offline: VIN decode falls back to the
   * local catalogue and recalls to the seeded list.
   */
  public record Nhtsa(
      @DefaultValue("true") boolean enabled,
      @DefaultValue("https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues") String vpicUrl,
      @DefaultValue("https://api.nhtsa.gov/recalls/recallsByVehicle") String recallsUrl,
      @DefaultValue("PT2S") Duration timeout) {}
}
