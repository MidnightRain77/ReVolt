package com.revolt.gateway.adapters;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for the seeded DMS repair-order feed. */
public interface DmsRepairOrderRepository extends JpaRepository<DmsRepairOrder, UUID> {

  List<DmsRepairOrder> findByVinOrderByOpenedOnDesc(String vin);

  boolean existsByVinAndRepairOrderNo(String vin, String repairOrderNo);
}
