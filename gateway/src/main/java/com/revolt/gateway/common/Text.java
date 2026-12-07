package com.revolt.gateway.common;

import java.util.Arrays;
import java.util.Locale;
import java.util.stream.Collectors;

/** Small string helpers shared by the catalogue and the adapters. */
public final class Text {

  private Text() {}

  /**
   * Catalogue slug for a make and model, e.g. {@code Volkswagen} + {@code ID.4} → {@code
   * volkswagen-id-4}. This is the key the ml-service's cohort table is built on, so it must match
   * {@code ev_models.csv} exactly; {@code EvModelSlugTest} pins every catalogue row.
   */
  public static String slug(String make, String model) {
    String raw = (make == null ? "" : make) + "-" + (model == null ? "" : model);
    return raw.toLowerCase(Locale.ROOT)
        .replaceAll("[^a-z0-9]+", "-")
        .replaceAll("^-+", "")
        .replaceAll("-+$", "");
  }

  /** {@code MODEL 3} → {@code Model 3}, for values reported uppercase by an external API. */
  public static String titleCase(String value) {
    if (value == null || value.isBlank()) {
      return value;
    }
    return Arrays.stream(value.trim().split("\\s+"))
        .map(
            word ->
                word.isEmpty()
                    ? word
                    : Character.toUpperCase(word.charAt(0))
                        + word.substring(1).toLowerCase(Locale.ROOT))
        .collect(Collectors.joining(" "));
  }
}
