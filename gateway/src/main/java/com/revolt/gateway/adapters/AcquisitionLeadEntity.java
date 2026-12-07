package com.revolt.gateway.adapters;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/** A lead received by the MOCK Vehicle Acquisition AI receiver (CLAUDE.md §10). */
@Entity
@Table(name = "acquisition_lead")
@Getter
@Setter
@NoArgsConstructor
public class AcquisitionLeadEntity {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, length = 17)
  private String vin;

  @Column(name = "appraisal_id")
  private UUID appraisalId;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(nullable = false, columnDefinition = "jsonb")
  private JsonNode payload;

  @Column(nullable = false, length = 32)
  private String source;

  @Column(name = "received_at", nullable = false)
  private Instant receivedAt;
}
