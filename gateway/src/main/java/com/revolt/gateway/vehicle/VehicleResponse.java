package com.revolt.gateway.vehicle;

import io.swagger.v3.oas.annotations.media.Schema;
import java.time.LocalDate;
import java.util.UUID;

/** A stored vehicle, as returned by {@code /api/vehicles}. */
public record VehicleResponse(
    UUID id,
    @Schema(examples = "KM8KR8A1XNU900002") String vin,
    int modelYear,
    int odometerMiles,
    ClimateZone climateZone,
    LocalDate inServiceDate,
    LocalDate packReplacedOn,
    boolean synthetic,
    EvModelResponse evModel) {

  static VehicleResponse from(Vehicle vehicle) {
    return new VehicleResponse(
        vehicle.getId(),
        vehicle.getVin(),
        vehicle.getModelYear(),
        vehicle.getOdometerMiles(),
        vehicle.getClimateZone(),
        vehicle.getInServiceDate(),
        vehicle.getPackReplacedOn(),
        vehicle.isSynthetic(),
        EvModelResponse.from(vehicle.getEvModel()));
  }
}
