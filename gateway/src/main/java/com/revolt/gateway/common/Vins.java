package com.revolt.gateway.common;

import java.util.Locale;
import java.util.Map;
import java.util.Optional;

/**
 * VIN syntax and ISO 3779 check-digit validation.
 *
 * <p>A VIN is 17 characters from {@code [A-HJ-NPR-Z0-9]} (I, O and Q are excluded because they are
 * confusable with 1, 0 and 0), and position 9 is a check digit computed from the other 16.
 * North-American VINs always carry it; the demo cars in {@code data/demo/demo_cars.json} do too.
 */
public final class Vins {

  public static final int LENGTH = 17;

  private static final String ALLOWED = "0123456789ABCDEFGHJKLMNPRSTUVWXYZ";
  private static final int[] WEIGHTS = {8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2};
  private static final Map<Character, Integer> TRANSLITERATION =
      Map.ofEntries(
          Map.entry('A', 1),
          Map.entry('B', 2),
          Map.entry('C', 3),
          Map.entry('D', 4),
          Map.entry('E', 5),
          Map.entry('F', 6),
          Map.entry('G', 7),
          Map.entry('H', 8),
          Map.entry('J', 1),
          Map.entry('K', 2),
          Map.entry('L', 3),
          Map.entry('M', 4),
          Map.entry('N', 5),
          Map.entry('P', 7),
          Map.entry('R', 9),
          Map.entry('S', 2),
          Map.entry('T', 3),
          Map.entry('U', 4),
          Map.entry('V', 5),
          Map.entry('W', 6),
          Map.entry('X', 7),
          Map.entry('Y', 8),
          Map.entry('Z', 9));

  private Vins() {}

  /** Upper-cases and trims a VIN so storage and lookups never depend on how it was typed. */
  public static String normalize(String vin) {
    return vin == null ? null : vin.trim().toUpperCase(Locale.ROOT);
  }

  /**
   * Explains why {@code vin} is not a valid VIN, or returns empty when it is valid.
   *
   * @param vin a raw or normalized VIN
   * @return the first problem found, phrased for an API client
   */
  public static Optional<String> problem(String vin) {
    if (vin == null || vin.isBlank()) {
      return Optional.of("VIN is required");
    }
    String normalized = normalize(vin);
    if (normalized.length() != LENGTH) {
      return Optional.of("VIN must be exactly 17 characters");
    }
    for (int i = 0; i < normalized.length(); i++) {
      if (ALLOWED.indexOf(normalized.charAt(i)) < 0) {
        return Optional.of("VIN may only contain A-Z and 0-9, excluding I, O and Q");
      }
    }
    if (!checkDigitMatches(normalized)) {
      return Optional.of("VIN check digit (character 9) does not match the rest of the VIN");
    }
    return Optional.empty();
  }

  public static boolean isValid(String vin) {
    return problem(vin).isEmpty();
  }

  private static boolean checkDigitMatches(String vin) {
    int sum = 0;
    for (int i = 0; i < LENGTH; i++) {
      char c = vin.charAt(i);
      int value = Character.isDigit(c) ? c - '0' : TRANSLITERATION.get(c);
      sum += value * WEIGHTS[i];
    }
    int remainder = sum % 11;
    char expected = remainder == 10 ? 'X' : Character.forDigit(remainder, 10);
    return vin.charAt(8) == expected;
  }
}
