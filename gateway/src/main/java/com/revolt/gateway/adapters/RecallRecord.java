package com.revolt.gateway.adapters;

import java.util.Optional;

/** One NHTSA recall campaign relevant to a model year (CLAUDE.md §10). */
public record RecallRecord(
    String campaign, String component, String summary, String remedy, boolean batteryRelated) {

  /**
   * A recall counts as {@code RECALL_OPEN} only when its component text names the high-voltage or
   * traction battery: a seat-belt or lighting campaign must not block CPO eligibility.
   */
  public static RecallRecord of(
      String campaign, String component, String summary, String remedy) {
    return new RecallRecord(
        campaign, component, summary, remedy, mentionsHighVoltageBattery(component));
  }

  static boolean mentionsHighVoltageBattery(String component) {
    if (component == null) {
      return false;
    }
    String text = component.toLowerCase(java.util.Locale.ROOT);
    return text.contains("traction battery")
        || text.contains("high-voltage battery")
        || text.contains("high voltage battery")
        || text.contains("high-voltage battery pack");
  }
}
