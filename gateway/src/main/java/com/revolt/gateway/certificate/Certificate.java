package com.revolt.gateway.certificate;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.vehicle.Vehicle;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * A tamper-proof Battery Health Certificate (CLAUDE.md §6 {@code certificate}).
 *
 * <p>Entity only for this phase. {@code signature} will hold the hex HMAC-SHA256 over the canonical
 * JSON in {@code payload}; the public verify endpoint recomputes it. One certificate per appraisal
 * (unique constraint).
 */
@Entity
@Table(name = "certificate")
@Getter
@Setter
@NoArgsConstructor
public class Certificate {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "vehicle_id", nullable = false)
  private Vehicle vehicle;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "appraisal_id", nullable = false, unique = true)
  private Appraisal appraisal;

  @Column(name = "issued_at", nullable = false)
  private Instant issuedAt;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode payload;

  @Column(nullable = false, length = 64)
  private String signature;

  @Column(nullable = false)
  private boolean revoked;

  @PrePersist
  void stamp() {
    if (issuedAt == null) {
      issuedAt = Instant.now();
    }
  }
}
