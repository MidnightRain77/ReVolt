package com.revolt.gateway.adapters;

import com.revolt.gateway.vehicle.VehicleRepository;
import java.util.Optional;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/**
 * VIN decode with NHTSA disabled: the local catalogue only, labelled as the offline source.
 *
 * <p>A separate bean (not a flag inside the vPIC adapter) so a deployment with no internet cannot
 * accidentally make an outbound call, and so the mode is visible in the Spring context.
 */
@Component
@ConditionalOnProperty(name = "revolt.adapters.nhtsa.enabled", havingValue = "false")
public class OfflineVinDecoder extends AbstractVinDecoder {

  public OfflineVinDecoder(VehicleRepository vehicles) {
    super(vehicles);
  }

  @Override
  public Optional<DecodedVin> decode(String vin) {
    return catalogueFallback(vin, "local ev_models (NHTSA disabled)");
  }
}
