package com.revolt.gateway.common;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

/** ISO 3779 validation (CLAUDE.md §10: vehicles validate the VIN format and check digit). */
class VinsTest {

  @Test
  void acceptsTheFourSyntheticDemoVins() {
    assertThat(Vins.isValid("5YJ3EA1S8PF900001")).isTrue();
    assertThat(Vins.isValid("KM8KR8A1XNU900002")).isTrue();
    assertThat(Vins.isValid("3FMK1R5A0NM900003")).isTrue();
    assertThat(Vins.isValid("WVGF1E1A6MD900004")).isTrue();
  }

  @Test
  void acceptsLowerCaseAndSurroundingWhitespace() {
    assertThat(Vins.isValid(" 5yj3ea1s8pf900001 ")).isTrue();
    assertThat(Vins.normalize(" 5yj3ea1s8pf900001 ")).isEqualTo("5YJ3EA1S8PF900001");
  }

  @Test
  void rejectsAWrongCheckDigit() {
    assertThat(Vins.problem("5YJ3EA1S9PF900001"))
        .hasValueSatisfying(message -> assertThat(message).contains("check digit"));
  }

  @Test
  void rejectsShortVins() {
    assertThat(Vins.problem("5YJ3EA1S8PF90000"))
        .hasValueSatisfying(message -> assertThat(message).contains("17 characters"));
  }

  @Test
  void rejectsTheConfusableLettersIOAndQ() {
    assertThat(Vins.problem("5YJ3EA1S8PF9012O1"))
        .hasValueSatisfying(message -> assertThat(message).contains("excluding I, O and Q"));
  }

  @Test
  void rejectsBlank() {
    assertThat(Vins.problem("  "))
        .hasValueSatisfying(message -> assertThat(message).contains("required"));
    assertThat(Vins.problem(null)).isPresent();
  }

  @Test
  void treatsTheCheckDigitXAsTen() {
    assertThat(Vins.isValid("KM8KR8A1XNU900002")).isTrue();
  }
}
