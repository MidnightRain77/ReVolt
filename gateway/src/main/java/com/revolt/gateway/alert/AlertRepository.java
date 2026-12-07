package com.revolt.gateway.alert;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for service-lane alerts. */
public interface AlertRepository extends JpaRepository<Alert, UUID> {

  List<Alert> findByStatusOrderByCreatedAtDesc(AlertStatus status);

  List<Alert> findByVehicleVinOrderByCreatedAtDesc(String vin);

  boolean existsByVehicleIdAndTypeAndStatus(UUID vehicleId, AlertType type, AlertStatus status);

  long countByStatus(AlertStatus status);
}
