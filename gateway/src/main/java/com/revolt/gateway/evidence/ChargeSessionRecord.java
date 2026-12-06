package com.revolt.gateway.evidence;

import java.math.BigDecimal;
import java.time.LocalDate;

/**
 * One validated charging session from the dealer or customer CSV.
 *
 * <p>Mirrors the demo file {@code data/demo/car2_charging.csv}. {@code deltaSocPct()} is derived,
 * not stored: the ml-service expects {@code delta_soc_pct} (§7.1) while the upload carries the two
 * SOC endpoints it was computed from.
 */
public record ChargeSessionRecord(
    String sessionId,
    LocalDate startedAt,
    BigDecimal socStart,
    BigDecimal socEnd,
    BigDecimal kwhGrid,
    String chargerType,
    BigDecimal ambientC) {

  public BigDecimal deltaSocPct() {
    return socEnd.subtract(socStart);
  }
}
