package com.revolt.gateway.appraisal;

import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for appraisals. */
public interface AppraisalRepository extends JpaRepository<Appraisal, UUID> {

  List<Appraisal> findByVehicleVinOrderByCreatedAtDesc(String vin);

  Optional<Appraisal> findFirstByVehicleVinOrderByCreatedAtDesc(String vin);

  List<Appraisal> findAllByOrderByCreatedAtDesc();
}
