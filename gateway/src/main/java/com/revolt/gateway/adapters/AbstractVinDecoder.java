package com.revolt.gateway.adapters;

import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleRepository;
import java.util.Optional;

/** Behaviour shared by the two VIN decoder beans. */
abstract class AbstractVinDecoder implements VinDecoderAdapter {

  protected final VehicleRepository vehicles;

  protected AbstractVinDecoder(VehicleRepository vehicles) {
    this.vehicles = vehicles;
  }

  protected Optional<DecodedVin> catalogueFallback(String vin, String note) {
    Vehicle vehicle = vehicles.findByVin(vin).orElse(null);
    return DecodedVin.fromCatalogue(vehicle, note);
  }
}
