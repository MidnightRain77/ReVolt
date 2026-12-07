package com.revolt.gateway.adapters;

import java.util.List;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/**
 * MOCK DMS adapter: reads the seeded {@code dms_repair_order} table.
 *
 * <p>Service visits carry the pack's SoH at each visit, which is what lets the timeline show a real
 * ageing curve instead of a single point.
 */
@Component
@ConditionalOnProperty(name = "revolt.adapters.dms", havingValue = "mock", matchIfMissing = true)
public class MockDmsAdapter implements DmsAdapter {

  private final DmsRepairOrderRepository repairOrders;

  public MockDmsAdapter(DmsRepairOrderRepository repairOrders) {
    this.repairOrders = repairOrders;
  }

  @Override
  public List<DmsRepairOrder> repairOrders(String vin) {
    return repairOrders.findByVinOrderByOpenedOnDesc(vin);
  }
}
