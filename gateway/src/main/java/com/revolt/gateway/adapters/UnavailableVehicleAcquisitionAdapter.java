package com.revolt.gateway.adapters;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/** Fails startup when {@code ADAPTERS_ACQUISITION_MODE=real}: no partner contract is configured. */
@Component
@ConditionalOnProperty(name = "revolt.adapters.acquisition", havingValue = "real")
public class UnavailableVehicleAcquisitionAdapter implements VehicleAcquisitionAdapter {

  public UnavailableVehicleAcquisitionAdapter() {
    throw new IllegalStateException(
        "ADAPTERS_ACQUISITION_MODE=real requires a Vehicle Acquisition AI contract and "
            + "credentials; this prototype only ships the MOCK adapter. "
            + "Set ADAPTERS_ACQUISITION_MODE=mock.");
  }

  @Override
  public void send(AcquisitionLeadRequest lead) {
    throw new UnsupportedOperationException("unreachable");
  }
}
