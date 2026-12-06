package com.revolt.gateway.vehicle;

import java.math.BigDecimal;
import java.util.UUID;

/** Catalogue data returned with a vehicle. */
public record EvModelResponse(
    UUID id,
    String make,
    String model,
    int yearFrom,
    Integer yearTo,
    BigDecimal usableKwh,
    Chemistry chemistry,
    int warrantyYears,
    int warrantyMiles,
    BigDecimal warrantySohFloorPct,
    BigDecimal msrpUsd,
    BigDecimal packReplacementCostUsd,
    String source) {

  static EvModelResponse from(EvModel model) {
    if (model == null) {
      return null;
    }
    return new EvModelResponse(
        model.getId(),
        model.getMake(),
        model.getModel(),
        model.getYearFrom(),
        model.getYearTo(),
        model.getUsableKwh(),
        model.getChemistry(),
        model.getWarrantyYears(),
        model.getWarrantyMiles(),
        model.getWarrantySohFloorPct(),
        model.getMsrpUsd(),
        model.getPackReplacementCostUsd(),
        model.getSource());
  }
}
