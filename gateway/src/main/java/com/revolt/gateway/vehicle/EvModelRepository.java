package com.revolt.gateway.vehicle;

import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for the EV catalogue. */
public interface EvModelRepository extends JpaRepository<EvModel, UUID> {

  Optional<EvModel> findByMakeIgnoreCaseAndModelIgnoreCaseAndYearFrom(
      String make, String model, int yearFrom);
}
