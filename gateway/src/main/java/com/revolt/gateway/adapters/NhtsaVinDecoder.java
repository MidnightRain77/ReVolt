package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.common.Text;
import com.revolt.gateway.config.AdapterProperties;
import com.revolt.gateway.vehicle.VehicleRepository;
import java.net.URI;
import java.time.Duration;
import java.util.Optional;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.util.UriComponentsBuilder;

/**
 * Real VIN decode through NHTSA vPIC ({@code DecodeVinValues}), enabled by {@code
 * NHTSA_ENABLED=true} (the default) — CLAUDE.md §10.
 *
 * <p>Results are cached in Redis for 24 h keyed by VIN. On a timeout, an HTTP error or a blank
 * answer the adapter falls back to the local {@code ev_models} row and marks the result as a
 * fallback, so a government API outage never blocks an appraisal.
 */
@Component
@ConditionalOnProperty(
    name = "revolt.adapters.nhtsa.enabled",
    havingValue = "true",
    matchIfMissing = true)
public class NhtsaVinDecoder extends AbstractVinDecoder {

  private static final Logger log = LoggerFactory.getLogger(NhtsaVinDecoder.class);

  private final ReferenceCache cache;
  private final ObjectMapper objectMapper;
  private final RestClient client;
  private final String vpicUrl;

  public NhtsaVinDecoder(
      VehicleRepository vehicles,
      ReferenceCache cache,
      ObjectMapper objectMapper,
      AdapterProperties properties) {
    super(vehicles);
    this.cache = cache;
    this.objectMapper = objectMapper;
    this.vpicUrl = properties.nhtsa().vpicUrl();
    Duration timeout = properties.nhtsa().timeout();

    SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
    requestFactory.setConnectTimeout((int) timeout.toMillis());
    requestFactory.setReadTimeout((int) timeout.toMillis());
    this.client = RestClient.builder().requestFactory(requestFactory).build();
  }

  @Override
  public Optional<DecodedVin> decode(String vin) {
    try {
      String json = cache.vinDecode("vpic:" + vin, () -> fetch(vin));
      return parse(vin, json).or(() -> catalogueFallback(vin, "local ev_models (vPIC blank)"));
    } catch (RuntimeException ex) {
      log.warn("NHTSA vPIC decode failed for {}: {}", vin, ex.toString());
      return catalogueFallback(vin, "local ev_models (vPIC unreachable)");
    }
  }

  private String fetch(String vin) {
    URI uri =
        UriComponentsBuilder.fromHttpUrl(vpicUrl)
            .pathSegment(vin)
            .queryParam("format", "json")
            .build()
            .encode()
            .toUri();
    return client.get().uri(uri).retrieve().body(String.class);
  }

  private Optional<DecodedVin> parse(String vin, String json) {
    try {
      JsonNode results = objectMapper.readTree(json).path("Results");
      if (!results.isArray() || results.isEmpty()) {
        return Optional.empty();
      }
      JsonNode row = results.get(0);
      String make = Text.titleCase(row.path("Make").asText(""));
      String model = row.path("Model").asText("");
      if (make.isBlank() || model.isBlank()) {
        return Optional.empty();
      }
      String yearText = row.path("ModelYear").asText("");
      Integer year = yearText.isBlank() ? null : Integer.valueOf(yearText);
      var vehicle = vehicles.findByVin(vin).orElse(null);
      return Optional.of(
          new DecodedVin(
              vin,
              make,
              model,
              year,
              vehicle != null && vehicle.isSynthetic(),
              "NHTSA vPIC",
              false));
    } catch (com.fasterxml.jackson.core.JsonProcessingException ex) {
      log.warn("Could not parse vPIC response for {}: {}", vin, ex.getOriginalMessage());
      return Optional.empty();
    } catch (NumberFormatException ex) {
      return Optional.empty();
    }
  }
}
