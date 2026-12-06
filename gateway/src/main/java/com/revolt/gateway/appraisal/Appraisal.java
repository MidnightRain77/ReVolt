package com.revolt.gateway.appraisal;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.vehicle.Vehicle;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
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
 * A stored scoring result (CLAUDE.md §6 {@code appraisal}).
 *
 * <p>Entity only for this phase: the appraisal pipeline (estimate → offer → route → explain) lands
 * with the ml-service wiring. The columns already carry what §13 requires for auditability — the
 * model version, config hash, actor and the full flags/contributions/forecast/offer JSON.
 */
@Entity
@Table(name = "appraisal")
@Getter
@Setter
@NoArgsConstructor
public class Appraisal {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "vehicle_id", nullable = false)
  private Vehicle vehicle;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "created_by", nullable = false, length = 320)
  private String createdBy;

  @Column(name = "model_version", nullable = false, length = 64)
  private String modelVersion;

  @Column(name = "config_hash", length = 64)
  private String configHash;

  @Column(name = "soh_mean", nullable = false, precision = 6, scale = 3)
  private BigDecimal sohMean;

  @Column(name = "soh_sigma", nullable = false, precision = 6, scale = 4)
  private BigDecimal sohSigma;

  @Column(name = "ci_low", nullable = false, precision = 6, scale = 3)
  private BigDecimal ciLow;

  @Column(name = "ci_high", nullable = false, precision = 6, scale = 3)
  private BigDecimal ciHigh;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode flags;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode contributions;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode forecast;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode offer;

  @Enumerated(EnumType.STRING)
  @Column(length = 16)
  private Route route;

  @Column(name = "explanation_text", length = 4000)
  private String explanationText;

  @PrePersist
  void stampCreatedAt() {
    if (createdAt == null) {
      createdAt = Instant.now();
    }
  }
}
