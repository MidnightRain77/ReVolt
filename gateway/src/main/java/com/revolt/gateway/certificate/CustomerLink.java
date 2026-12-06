package com.revolt.gateway.certificate;

import com.revolt.gateway.appraisal.Appraisal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

/**
 * A public customer offer link (CLAUDE.md §6 {@code customer_link}).
 *
 * <p>The random token is shown once and only its SHA-256 hash is stored, so a database leak does
 * not hand out working links. Entity only for this phase.
 */
@Entity
@Table(name = "customer_link")
@Getter
@Setter
@NoArgsConstructor
public class CustomerLink {

  @Id
  @Column(name = "token_hash", nullable = false, length = 64)
  private String tokenHash;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "appraisal_id", nullable = false)
  private Appraisal appraisal;

  @Column(name = "expires_at", nullable = false)
  private Instant expiresAt;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @PrePersist
  void stamp() {
    if (createdAt == null) {
      createdAt = Instant.now();
    }
  }
}
