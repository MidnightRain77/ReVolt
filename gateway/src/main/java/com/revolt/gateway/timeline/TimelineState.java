package com.revolt.gateway.timeline;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * Filtered battery timeline per vehicle (CLAUDE.md §6 {@code timeline_state}, §7.6).
 *
 * <p>One row per vehicle: the Kalman estimate {@code (soh, rate)} at time {@code t} (years since
 * in-service or pack replacement), with the covariance matrix in {@code cov}. Entity only for this
 * phase; the timeline endpoints arrive with the ml-service wiring.
 */
@Entity
@Table(name = "timeline_state")
@Getter
@Setter
@NoArgsConstructor
public class TimelineState {

  @Id
  @Column(name = "vehicle_id", nullable = false)
  private UUID vehicleId;

  @Column(nullable = false, precision = 10, scale = 4)
  private BigDecimal t;

  @Column(nullable = false, precision = 6, scale = 3)
  private BigDecimal soh;

  @Column(nullable = false, precision = 6, scale = 3)
  private BigDecimal rate;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode cov;

  @Column(name = "updated_at", nullable = false)
  private Instant updatedAt;
}
