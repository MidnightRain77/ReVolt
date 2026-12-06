package com.revolt.gateway.timeline;

import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for per-vehicle Kalman state. */
public interface TimelineStateRepository extends JpaRepository<TimelineState, UUID> {}
