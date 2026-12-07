package com.revolt.gateway.adapters;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/**
 * Offline recalls ({@code NHTSA_ENABLED=false}): the seeded demo list only, clearly marked as such.
 * Keeps a venue with no internet fully functional.
 */
@Component
@ConditionalOnProperty(name = "revolt.adapters.nhtsa.enabled", havingValue = "false")
public class OfflineRecallAdapter implements RecallAdapter {

  private final SeededRecallCatalogue seeded;

  public OfflineRecallAdapter(SeededRecallCatalogue seeded) {
    this.seeded = seeded;
  }

  @Override
  public RecallLookup lookup(RecallQuery query) {
    return new RecallLookup(seeded.lookup(query), "seeded demo list (NHTSA disabled)", true);
  }
}
