package com.revolt.gateway.support;

import java.util.Map;

/** Builds valid VINs for tests by recomputing position 9. */
public final class TestVins {

  private static final int[] WEIGHTS = {8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2};
  private static final Map<Character, Integer> VALUES =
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

  private TestVins() {}

  /**
   * Returns {@code template} with position 9 replaced by the correct check digit.
   *
   * @param template a 17-character VIN-shaped string whose 9th character may be anything
   */
  public static String valid(String template) {
    if (template.length() != 17) {
      throw new IllegalArgumentException("template must be 17 characters");
    }
    int sum = 0;
    for (int i = 0; i < 17; i++) {
      if (i == 8) {
        continue;
      }
      char c = template.charAt(i);
      int value = Character.isDigit(c) ? c - '0' : VALUES.get(c);
      sum += value * WEIGHTS[i];
    }
    int remainder = sum % 11;
    char check = remainder == 10 ? 'X' : Character.forDigit(remainder, 10);
    return template.substring(0, 8) + check + template.substring(9);
  }
}
