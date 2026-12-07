package com.revolt.gateway.adapters;

import com.revolt.gateway.vehicle.Vehicle;
import java.util.Optional;

/**
 * A VIN decode result.
 *
 * @param source who answered — "NHTSA vPIC" or the local catalogue
 * @param fallback true when the external decoder was disabled or failed and catalogue data was
 *     used instead
 */
public record DecodedVin(
    String vin,
    String make,
    String model,
    Integer modelYear,
    boolean synthetic,
    String source,
    boolean fallback) {

  /** Catalogue-backed decode for a stored vehicle, used when vPIC is disabled or unreachable. */
  public static Optional<DecodedVin> fromCatalogue(Vehicle vehicle, String note) {
    if (vehicle == null || vehicle.getEvModel() == null) {
      return Optional.empty();
    }
    return Optional.of(
        new DecodedVin(
            vehicle.getVin(),
            vehicle.getEvModel().getMake(),
            vehicle.getEvModel().getModel(),
            vehicle.getModelYear(),
            vehicle.isSynthetic(),
            note,
            true));
  }
}
