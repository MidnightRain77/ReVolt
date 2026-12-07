package com.revolt.gateway.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.io.IOException;
import java.io.InputStream;
import java.util.Map;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * ReVolt as a set of tools an orchestrator agent can call (CLAUDE.md §4, §10, §15).
 *
 * <p>{@code GET /api/agent/tools} publishes an OpenAPI 3.1 document written for LLM tool selection:
 * one operation per tool, with the description saying when to use it and what it will not do. The
 * operations themselves live under {@code /api/agent/*} and are thin — every number still comes
 * from the ml-service through {@link AgentToolService}.
 *
 * <p>Authorisation is the service-account role: only a {@code Role.AGENT} token passes (its access
 * token also carries {@code scope: agent}). An appraiser or manager token gets 403 here and an
 * agent token gets 403 on every human endpoint, so the two surfaces cannot be confused.
 */
@RestController
@RequestMapping(path = "/api/agent", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasRole('AGENT')")
@Tag(name = "Agent tools", description = "Read-only battery tools for an orchestrator agent")
public class AgentToolsController {

  private final AgentToolService tools;
  private final JsonNode toolsDocument;

  public AgentToolsController(AgentToolService tools) {
    this.tools = tools;
    this.toolsDocument = loadToolsDocument();
  }

  /** The machine-readable tool catalogue (OpenAPI 3.1, also the source the MCP server mirrors). */
  @GetMapping("/tools")
  @Operation(summary = "Describe the agent tools as an OpenAPI 3.1 document")
  public JsonNode toolCatalogue() {
    return toolsDocument;
  }

  @GetMapping("/estimate_battery")
  @Operation(summary = "Battery state of health for a VIN, with its uncertainty")
  public Map<String, Object> estimateBattery(
      @RequestParam String vin, Authentication authentication) {
    return tools.estimateBattery(vin, AgentIdentity.actor(authentication.getName()));
  }

  @GetMapping("/price_trade_in")
  @Operation(summary = "The risk-aware trade-in offer for a VIN")
  public Map<String, Object> priceTradeIn(@RequestParam String vin, Authentication authentication) {
    return tools.priceTradeIn(vin, AgentIdentity.actor(authentication.getName()));
  }

  @GetMapping("/battery_timeline")
  @Operation(summary = "Ageing rate and the Kalman forecast at warranty end")
  public Map<String, Object> batteryTimeline(
      @RequestParam String vin, Authentication authentication) {
    return tools.batteryTimeline(vin, AgentIdentity.actor(authentication.getName()));
  }

  @GetMapping("/route_vehicle")
  @Operation(summary = "Disposition route (CPO / RETAIL / WHOLESALE / SECOND_LIFE) with reasons")
  public Map<String, Object> routeVehicle(@RequestParam String vin, Authentication authentication) {
    return tools.routeVehicle(vin, AgentIdentity.actor(authentication.getName()));
  }

  @GetMapping("/alerts")
  @Operation(summary = "Open service-lane alerts across the inventory")
  public Map<String, Object> listAlerts(
      @RequestParam(name = "limit", defaultValue = "20") int limit, Authentication authentication) {
    return tools.listAlerts(limit, AgentIdentity.actor(authentication.getName()));
  }

  private static JsonNode loadToolsDocument() {
    try (InputStream in = new ClassPathResource("agent-tools.openapi.json").getInputStream()) {
      return new ObjectMapper().readTree(in);
    } catch (IOException ex) {
      // A missing catalogue would leave an orchestrator guessing at tool contracts: fail loudly.
      throw new IllegalStateException("agent-tools.openapi.json is missing or unreadable", ex);
    }
  }
}
