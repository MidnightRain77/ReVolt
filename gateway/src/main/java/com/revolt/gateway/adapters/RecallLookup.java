package com.revolt.gateway.adapters;

import java.util.List;

/**
 * Result of a recall lookup.
 *
 * @param source provenance shown to the appraiser ("NHTSA", the seeded list, or a fallback)
 * @param offline true when the live API was disabled or unreachable
 */
public record RecallLookup(List<RecallRecord> recalls, String source, boolean offline) {

  public boolean hasBatteryRecall() {
    return recalls.stream().anyMatch(RecallRecord::batteryRelated);
  }

  public static RecallLookup none(String source) {
    return new RecallLookup(List.of(), source, false);
  }
}
