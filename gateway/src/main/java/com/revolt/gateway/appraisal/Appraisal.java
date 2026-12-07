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
 * <p>The columns carry what §13 requires for auditability — the model version, config hash, actor,
 * the evidence ids and the full flags/contributions/forecast/offer JSON — plus the complete
 * ml-service payload, which is what the vehicle page and the public offer render.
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

  /** True when the ml-service's numeric guardrail rejected the model answer (§15). */
  @Column(name = "explanation_guardrail_triggered", nullable = false)
  private boolean explanationGuardrailTriggered;

  /** The verbatim ml-service request, for replay and the copilot's hypothetical re-runs. */
  @JdbcTypeCode(SqlTypes.JSON)
  @Column(columnDefinition = "jsonb")
  private JsonNode request;

  /** Every evidence row this appraisal used (CLAUDE.md §13). */
  @JdbcTypeCode(SqlTypes.JSON)
  @Column(name = "evidence_ids", nullable = false, columnDefinition = "jsonb")
  private JsonNode evidenceIds;

  /** The complete ml-service response, so every client renders the numbers that were scored. */
  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode payload;

  @PrePersist
  void stampCreatedAt() {
    if (createdAt == null) {
      createdAt = Instant.now();
    }
  }
}
