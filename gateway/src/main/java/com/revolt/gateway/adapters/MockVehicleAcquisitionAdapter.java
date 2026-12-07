package com.revolt.gateway.adapters;

import com.revolt.gateway.config.AdapterProperties;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/**
 * MOCK Vehicle Acquisition AI: POSTs the lead to the gateway's own receiver
 * ({@code /api/mock/vehicle-acquisition/leads}), which stores it so the integration is inspectable
 * rather than disappearing into a webhook.
 */
@Component
@ConditionalOnProperty(
    name = "revolt.adapters.acquisition",
    havingValue = "mock",
    matchIfMissing = true)
public class MockVehicleAcquisitionAdapter implements VehicleAcquisitionAdapter {

  private static final Logger log = LoggerFactory.getLogger(MockVehicleAcquisitionAdapter.class);

  private final RestClient client;
  private final String webhookUrl;

  public MockVehicleAcquisitionAdapter(AdapterProperties properties) {
    this.webhookUrl = properties.acquisitionWebhookUrl();
    SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
    requestFactory.setConnectTimeout((int) Duration.ofSeconds(2).toMillis());
    requestFactory.setReadTimeout((int) Duration.ofSeconds(2).toMillis());
    this.client = RestClient.builder().requestFactory(requestFactory).build();
  }

  @Override
  public void send(AcquisitionLeadRequest lead) {
    client.post().uri(webhookUrl).body(lead).retrieve().toBodilessEntity();
    log.info("MOCK acquisition lead sent for {} ({})", lead.vin(), lead.signal());
  }
}
