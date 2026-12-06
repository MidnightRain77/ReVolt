package com.revolt.gateway.evidence;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for vehicle evidence. */
public interface EvidenceRepository extends JpaRepository<Evidence, UUID> {

  List<Evidence> findByVehicleVinOrderByCapturedAtDesc(String vin);

  long countByVehicleId(UUID vehicleId);
}
