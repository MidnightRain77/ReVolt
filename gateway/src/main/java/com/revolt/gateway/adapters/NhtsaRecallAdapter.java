package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.config.AdapterProperties;
import com.revolt.gateway.vehicle.VehicleRepository;
import java.net.URI;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.util.UriComponentsBuilder;

/**
 * Real NHTSA recall lookup ({@code recallsByVehicle}), enabled by {@code NHTSA_ENABLED=true} —
 * CLAUDE.md §10.
 *
 * <p><b>Recalls are per make/model/model year, not per VIN.</b> The lookup therefore asks for the
 * model year, and its answer means "this model year has this campaign", which is how NHTSA
 * publishes them.
 *
 * <p>Two deliberate choices keep the demo honest and reproducible:
 *
 * <ul>
 *   <li>Synthetic vehicles use the seeded list even when the live API is enabled. Real recall data
 *       would otherwise change the demo routes as NHTSA publishes new campaigns.
 *   <li>Any failure (timeout, HTTP error, bad JSON) falls back to the seeded list and reports
 *       {@code offline: true}, so a government API outage never blocks an appraisal.
 * </ul>
 */
@Component
@ConditionalOnProperty(
    name = "revolt.adapters.nhtsa.enabled",
    havingValue = "true",
    matchIfMissing = true)
public class NhtsaRecallAdapter implements RecallAdapter {

  private static final Logger log = LoggerFactory.getLogger(NhtsaRecallAdapter.class);

  private final ReferenceCache cache;
  private final SeededRecallCatalogue seeded;
  private final ObjectMapper objectMapper;
  private final RestClient client;
  private final String recallsUrl;

  public NhtsaRecallAdapter(
      ReferenceCache cache,
      SeededRecallCatalogue seeded,
      ObjectMapper objectMapper,
      AdapterProperties properties) {
    this.cache = cache;
    this.seeded = seeded;
    this.objectMapper = objectMapper;
    this.recallsUrl = properties.nhtsa().recallsUrl();

    Duration timeout = properties.nhtsa().timeout();
    SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
    requestFactory.setConnectTimeout((int) timeout.toMillis());
    requestFactory.setReadTimeout((int) timeout.toMillis());
    this.client = RestClient.builder().requestFactory(requestFactory).build();
  }

  @Override
  public RecallLookup lookup(RecallQuery query) {
    if (query.synthetic()) {
      return new RecallLookup(
          seeded.lookup(query), "seeded demo list (synthetic vehicle)", true);
    }
    String key =
        query.make().toLowerCase(java.util.Locale.ROOT)
            + "|"
            + query.model().toLowerCase(java.util.Locale.ROOT)
            + "|"
            + query.modelYear();
    try {
      String json = cache.recalls("nhtsa:" + key, () -> fetch(query));
      return new RecallLookup(parse(json), "NHTSA", false);
    } catch (RuntimeException ex) {
      log.warn("NHTSA recall lookup failed for {}: {}", key, ex.toString());
      return new RecallLookup(
          seeded.lookup(query), "seeded demo list (NHTSA unreachable)", true);
    }
  }

  private String fetch(RecallQuery query) {
    URI uri =
        UriComponentsBuilder.fromHttpUrl(recallsUrl)
            .queryParam("make", query.make())
            .queryParam("model", query.model())
            .queryParam("modelYear", query.modelYear())
            .build()
            .encode()
            .toUri();
    return client.get().uri(uri).retrieve().body(String.class);
  }

  private List<RecallRecord> parse(String json) {
    try {
      JsonNode results = objectMapper.readTree(json).path("results");
      List<RecallRecord> recalls = new ArrayList<>();
      for (JsonNode row : results) {
        recalls.add(
            RecallRecord.of(
                row.path("NHTSACampaignNumber").asText(""),
                row.path("Component").asText(""),
                row.path("Summary").asText(""),
                row.path("Remedy").asText("")));
      }
      return recalls;
    } catch (com.fasterxml.jackson.core.JsonProcessingException ex) {
      throw new IllegalStateException("unparseable NHTSA response", ex);
    }
  }
}
