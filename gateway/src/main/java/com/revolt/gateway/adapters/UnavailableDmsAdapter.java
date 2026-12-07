package com.revolt.gateway.adapters;

import java.util.List;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/** Fails startup when {@code ADAPTERS_DMS_MODE=real}: no DMS contract is configured. */
@Component
@ConditionalOnProperty(name = "revolt.adapters.dms", havingValue = "real")
public class UnavailableDmsAdapter implements DmsAdapter {

  public UnavailableDmsAdapter() {
    throw new IllegalStateException(
        "ADAPTERS_DMS_MODE=real requires a Tekion DMS contract and credentials; "
            + "this prototype only ships the MOCK adapter. Set ADAPTERS_DMS_MODE=mock.");
  }

  @Override
  public List<DmsRepairOrder> repairOrders(String vin) {
    throw new UnsupportedOperationException("unreachable");
  }
}
