package com.revolt.gateway.evidence;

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
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * One piece of battery evidence for a vehicle (CLAUDE.md §6 {@code evidence}).
 *
 * <p>{@code payload} keeps the uploaded shape verbatim (JSONB), so a re-score can replay exactly
 * what the dealer or customer provided; {@code capturedAt} is when the evidence was observed, not
 * when it was uploaded.
 */
@Entity
@Table(name = "evidence")
@Getter
@Setter
@NoArgsConstructor
public class Evidence {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "vehicle_id", nullable = false)
  private Vehicle vehicle;

  // Hibernate maps a one-character enum to CHAR by default; the column is varchar(1), so pin the
  // JDBC type to keep `ddl-auto: validate` honest against the Flyway migration.
  @Enumerated(EnumType.STRING)
  @JdbcTypeCode(SqlTypes.VARCHAR)
  @Column(nullable = false, length = 1)
  private EvidenceTier tier;

  @Enumerated(EnumType.STRING)
  @Column(name = "type", nullable = false, length = 24)
  private EvidenceType type;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode payload;

  @Column(name = "source_label", nullable = false, length = 128)
  private String sourceLabel;

  @Column(name = "captured_at", nullable = false)
  private Instant capturedAt;

  @Column(name = "created_by", nullable = false, length = 320)
  private String createdBy;
}
