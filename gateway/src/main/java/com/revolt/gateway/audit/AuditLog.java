package com.revolt.gateway.audit;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/** Append-only audit trail (CLAUDE.md §6 {@code audit_log}, §13). */
@Entity
@Table(name = "audit_log")
@Getter
@Setter
@NoArgsConstructor
public class AuditLog {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, length = 320)
  private String actor;

  @Enumerated(EnumType.STRING)
  @Column(name = "action", nullable = false, length = 48)
  private AuditAction action;

  @Column(name = "entity", nullable = false, length = 48)
  private String entity;

  @Column(name = "entity_id", length = 64)
  private String entityId;

  @Column(name = "at", nullable = false)
  private Instant at;

  @JdbcTypeCode(SqlTypes.JSON)
  @Column(name = "details", nullable = false, columnDefinition = "jsonb")
  private JsonNode details;

  @PrePersist
  void stamp() {
    if (at == null) {
      at = Instant.now();
    }
  }
}
