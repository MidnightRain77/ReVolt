package com.revolt.gateway.adapters;

import java.util.List;

/** Dealer-management-system repair-order feed (CLAUDE.md §10). MOCK in this prototype. */
public interface DmsAdapter {

  List<DmsRepairOrder> repairOrders(String vin);
}
