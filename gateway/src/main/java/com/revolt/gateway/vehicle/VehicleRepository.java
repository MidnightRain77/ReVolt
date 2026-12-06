package com.revolt.gateway.vehicle;

import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for appraised vehicles. */
public interface VehicleRepository extends JpaRepository<Vehicle, UUID> {

  Optional<Vehicle> findByVin(String vin);

  boolean existsByVin(String vin);

  List<Vehicle> findAllByOrderByVinAsc();
}
