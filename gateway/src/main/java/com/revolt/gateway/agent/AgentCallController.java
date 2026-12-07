package com.revolt.gateway.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditLog;
import com.revolt.gateway.audit.AuditLogRepository;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.data.domain.PageRequest;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * The human-readable view of what orchestrators have been doing (CLAUDE.md §13 audit, §15).
 *
 * <p>The Orchestration page's "Agent calls" section lists these rows: one per tool invocation, with
 * the {@code agent:<name>} actor and the tool's own summary. Reading it is an operator privilege;
 * an agent token cannot list its own trail.
 */
@RestController
@RequestMapping(path = "/api/audit", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Audit", description = "The audit trail operators can read")
public class AgentCallController {

  private final AuditLogRepository auditLogs;

  public AgentCallController(AuditLogRepository auditLogs) {
    this.auditLogs = auditLogs;
  }

  @GetMapping("/agent-calls")
  @Operation(summary = "Recent agent tool invocations, newest first")
  public List<AgentCallView> recentAgentCalls(
      @RequestParam(name = "limit", defaultValue = "20") int limit) {
    int capped = Math.max(1, Math.min(limit, 100));
    return auditLogs
        .findByActionOrderByAtDesc(AuditAction.AGENT_TOOL_INVOCATION, PageRequest.of(0, capped))
        .stream()
        .map(AgentCallView::from)
        .toList();
  }

  /** One audit row, with the tool's own details left as JSON for the table to read. */
  public record AgentCallView(UUID id, String actor, Instant at, JsonNode details) {

    static AgentCallView from(AuditLog entry) {
      return new AgentCallView(entry.getId(), entry.getActor(), entry.getAt(), entry.getDetails());
    }
  }
}
