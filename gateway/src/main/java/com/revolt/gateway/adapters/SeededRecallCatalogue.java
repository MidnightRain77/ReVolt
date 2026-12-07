package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

/**
 * The offline recall list for the demo cars (CLAUDE.md §10 fallback).
 *
 * <p>This is seeded, illustrative data — campaign ids are prefixed {@code SEED-} and no entry
 * claims to be a real NHTSA record. It exists so the demo is deterministic and works with
 * {@code NHTSA_ENABLED=false}; matching is by make, model and model year, exactly like the real
 * lookup, because NHTSA does not publish recalls per VIN.
 */
@Component
public class SeededRecallCatalogue {

  private static final Logger log = LoggerFactory.getLogger(SeededRecallCatalogue.class);
  private static final String RESOURCE = "reference/offline_recalls.json";

  private final List<Entry> entries = new ArrayList<>();

  public SeededRecallCatalogue(ObjectMapper objectMapper) {
    try (InputStream in = new ClassPathResource(RESOURCE).getInputStream()) {
      JsonNode root = objectMapper.readTree(in);
      for (JsonNode node : root.path("recalls")) {
        entries.add(
            new Entry(
                node.path("make").asText(),
                node.path("model").asText(),
                node.path("model_year").asInt(),
                node.path("campaign").asText(),
                node.path("component").asText(),
                node.path("summary").asText(),
                node.path("remedy").asText("Remedy not recorded in the seeded list.")));
      }
      log.info("Loaded {} seeded recall entries from {}", entries.size(), RESOURCE);
    } catch (IOException ex) {
      log.warn("Could not read {}; the offline recall list is empty", RESOURCE, ex);
    }
  }

  public List<RecallRecord> lookup(RecallQuery query) {
    return entries.stream()
        .filter(entry -> entry.matches(query))
        .map(
            entry ->
                RecallRecord.of(
                    entry.campaign, entry.component, entry.summary, entry.remedy))
        .toList();
  }

  private record Entry(
      String make,
      String model,
      int modelYear,
      String campaign,
      String component,
      String summary,
      String remedy) {

    boolean matches(RecallQuery query) {
      return make.equalsIgnoreCase(query.make())
          && model.equalsIgnoreCase(query.model())
          && modelYear == query.modelYear()
          && component.toLowerCase(Locale.ROOT).contains("battery");
    }
  }
}
