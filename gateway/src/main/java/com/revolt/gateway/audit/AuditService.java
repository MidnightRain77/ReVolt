package com.revolt.gateway.audit;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

/**
 * Writes audit rows (CLAUDE.md §13: every login, vehicle create and evidence create).
 *
 * <p>Each entry runs in its own transaction ({@code REQUIRES_NEW}) so a later rollback of the
 * business operation cannot erase the record that the operation was attempted — and a failed login
 * is still audited. Auditing must never break the request: a write failure is logged, not rethrown.
 */
@Service
public class AuditService {

  private static final Logger log = LoggerFactory.getLogger(AuditService.class);

  private final AuditLogRepository repository;
  private final ObjectMapper objectMapper;

  public AuditService(AuditLogRepository repository, ObjectMapper objectMapper) {
    this.repository = repository;
    this.objectMapper = objectMapper;
  }

  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public void record(
      String actor,
      AuditAction action,
      String entity,
      String entityId,
      Map<String, Object> details) {
    try {
      AuditLog entry = new AuditLog();
      entry.setActor(actor == null || actor.isBlank() ? "anonymous" : actor);
      entry.setAction(action);
      entry.setEntity(entity);
      entry.setEntityId(entityId);
      entry.setDetails(objectMapper.valueToTree(details == null ? Map.of() : details));
      repository.save(entry);
    } catch (RuntimeException ex) {
      log.error("Could not write audit entry {} on {}", action, entity, ex);
    }
  }
}
