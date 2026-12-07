package com.revolt.gateway.adapters;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for leads received by the MOCK acquisition receiver. */
public interface AcquisitionLeadRepository extends JpaRepository<AcquisitionLeadEntity, UUID> {

  List<AcquisitionLeadEntity> findTop100ByOrderByReceivedAtDesc();

  List<AcquisitionLeadEntity> findByVinOrderByReceivedAtDesc(String vin);
}
