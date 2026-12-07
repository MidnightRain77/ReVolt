package com.revolt.gateway.audit;

import java.util.List;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for the audit trail. */
public interface AuditLogRepository extends JpaRepository<AuditLog, UUID> {

  List<AuditLog> findByActionOrderByAtDesc(AuditAction action);

  List<AuditLog> findByActionOrderByAtDesc(AuditAction action, Pageable pageable);

  List<AuditLog> findByEntityAndEntityIdOrderByAtDesc(String entity, String entityId);
}
