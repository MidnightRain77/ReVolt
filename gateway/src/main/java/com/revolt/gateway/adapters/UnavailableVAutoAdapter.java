package com.revolt.gateway.adapters;

import com.revolt.gateway.vehicle.EvModel;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/**
 * Fails startup when {@code ADAPTERS_VAUTO_MODE=real}.
 *
 * <p>There is no vAuto partner credential in this prototype, and a silently faked "real" valuation
 * would be worse than an honest refusal: the stack stops with a message naming the missing
 * contract instead of pricing trade-ins off an unimplemented adapter.
 */
@Component
@ConditionalOnProperty(name = "revolt.adapters.vauto", havingValue = "real")
public class UnavailableVAutoAdapter implements VAutoAdapter {

  public UnavailableVAutoAdapter() {
    throw new IllegalStateException(
        "ADAPTERS_VAUTO_MODE=real requires a vAuto partner contract and credentials; "
            + "this prototype only ships the MOCK adapter. Set ADAPTERS_VAUTO_MODE=mock.");
  }

  @Override
  public BookValue bookValue(EvModel model, double ageYears, int odometerMiles) {
    throw new UnsupportedOperationException("unreachable");
  }
}
