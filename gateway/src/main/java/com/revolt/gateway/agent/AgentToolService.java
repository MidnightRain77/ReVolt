package com.revolt.gateway.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.revolt.gateway.alert.Alert;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.appraisal.AppraisalService;
import com.revolt.gateway.appraisal.AppraisalView;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.NotFoundException;
import com.revolt.gateway.timeline.TimelineState;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * The five read-mostly tools an orchestrator agent can call (CLAUDE.md §4 "better orchestration",
 * §10 agent tools, §15).
 *
 * <p>This service is a thin projection over the machinery a human appraisal already uses: it never
 * recomputes a number (§2.5). {@code estimate_battery} reuses the latest stored appraisal and only
 * runs a fresh one when the vehicle has none; the other tools read that appraisal's offer, route,
 * forecast and warranty. Every answer carries the uncertainty (§2.2) — never a bare SoH.
 *
 * <p>Each call is audited as {@code agent:<name>} with action {@code AGENT_TOOL_INVOCATION}, which
 * is what the Orchestration page lists.
 */
@Service
public class AgentToolService {

  private static final int MAX_ALERTS = 50;

  private final AppraisalService appraisals;
  private final VehicleService vehicles;
  private final TimelineStateRepository timelines;
  private final AlertRepository alerts;
  private final AuditService auditService;

  public AgentToolService(
      AppraisalService appraisals,
      VehicleService vehicles,
      TimelineStateRepository timelines,
      AlertRepository alerts,
      AuditService auditService) {
    this.appraisals = appraisals;
    this.vehicles = vehicles;
    this.timelines = timelines;
    this.alerts = alerts;
    this.auditService = auditService;
  }

  /** {@code estimate_battery}: SoH with its sigma and 90% CI, the flags and the evidence tiers. */
  public Map<String, Object> estimateBattery(String vin, String agent) {
    AppraisalView view = latestOrNew(vin, agent);
    Map<String, Object> out = health(view);
    out.put("evidence_tiers", textList(view.payload().path("fusion").path("tiers_present")));
    out.put("route", view.route());
    audit(agent, "estimate_battery", view.vin(), details("soh_mean", view.sohMean()));
    return out;
  }

  /** {@code price_trade_in}: the stored offer waterfall plus the next Evidence Bonus. */
  public Map<String, Object> priceTradeIn(String vin, String agent) {
    AppraisalView view = latestOrNew(vin, agent);
    JsonNode offer = view.offer();
    Map<String, Object> out = health(view);
    out.put("v_book_usd", num(offer, "v_book_usd"));
    out.put("battery_adj_usd", num(offer, "battery_adj_usd"));
    out.put("reserve_usd", num(offer, "reserve_usd"));
    out.put("offer_usd", num(offer, "offer_usd"));
    out.put("soh_ref", num(offer, "soh_ref"));
    out.put("coverage", num(offer, "coverage"));
    out.put("p_below_floor", num(offer, "p_below_floor"));
    out.put("route", view.route());

    JsonNode ladder = view.ladder();
    Map<String, Object> bonus = new LinkedHashMap<>();
    bonus.put("next_evidence", text(ladder.path("next_evidence")));
    bonus.put("next_achievable_bonus_usd", num(ladder, "next_achievable_bonus_usd"));
    out.put("evidence_bonus", bonus);

    audit(agent, "price_trade_in", view.vin(), details("offer_usd", num(offer, "offer_usd")));
    return out;
  }

  /**
   * {@code get_battery_timeline}: where the pack is now, how fast it is ageing, and where the
   * Kalman forecast puts it at warranty end — with the probability of dropping below the warranty
   * floor.
   *
   * <p>Deliberately not transactional: {@link #latestOrNew} may have to run and store a fresh
   * appraisal, and joining a read-only transaction would give it a MANUAL flush mode.
   */
  public Map<String, Object> batteryTimeline(String vin, String agent) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    AppraisalView view = latestOrNew(vin, agent);
    TimelineState state = timelines.findById(vehicle.getId()).orElse(null);

    Map<String, Object> out = health(view);
    out.put("rate_pct_per_year", state == null ? null : state.getRate());

    JsonNode points = view.forecast().path("points");
    if (points.isArray() && !points.isEmpty()) {
      JsonNode last = points.get(points.size() - 1);
      Map<String, Object> projection = new LinkedHashMap<>();
      projection.put("t_years", num(last, "t_years"));
      projection.put("mean", num(last, "mean"));
      projection.put("sigma", num(last, "sigma"));
      out.put("forecast_at_warranty_end", projection);
    } else {
      out.put("forecast_at_warranty_end", null);
    }
    out.put("p_below_floor", num(view.payload(), "p_below_floor"));

    JsonNode warranty = view.payload().path("warranty");
    Map<String, Object> terms = new LinkedHashMap<>();
    terms.put("ends_on", text(warranty.path("ends_on")));
    terms.put("soh_floor_pct", num(warranty, "soh_floor_pct"));
    terms.put("years_remaining", num(warranty, "years_remaining"));
    out.put("warranty", terms);

    audit(agent, "get_battery_timeline", view.vin(), details("rate", out.get("rate_pct_per_year")));
    return out;
  }

  /** {@code route_vehicle}: the disposition decision and the reasons behind it. */
  public Map<String, Object> routeVehicle(String vin, String agent) {
    AppraisalView view = latestOrNew(vin, agent);
    Map<String, Object> out = health(view);
    out.put("route", view.route());
    out.put("reasons", view.reasons());
    out.put(
        "ci_half_width",
        view.ciHigh() == null || view.ciLow() == null
            ? null
            : round((view.ciHigh().doubleValue() - view.ciLow().doubleValue()) / 2.0, 3));
    audit(agent, "route_vehicle", view.vin(), details("route", view.route()));
    return out;
  }

  /** {@code list_alerts}: the open service-lane alerts, newest first. */
  @Transactional(readOnly = true)
  public Map<String, Object> listAlerts(int limit, String agent) {
    int capped = Math.max(1, Math.min(limit, MAX_ALERTS));
    List<Map<String, Object>> rows = new ArrayList<>();
    for (Alert alert :
        alerts.findByStatusOrderByCreatedAtDesc(AlertStatus.OPEN).stream().limit(capped).toList()) {
      Map<String, Object> row = new LinkedHashMap<>();
      row.put("id", alert.getId().toString());
      row.put("vin", alert.getVehicle().getVin());
      row.put("type", alert.getType().name());
      row.put("message", alert.getPayload().path("message").asText(null));
      row.put("value", num(alert.getPayload(), "value"));
      row.put("created_at", alert.getCreatedAt());
      rows.add(row);
    }
    audit(agent, "list_alerts", null, details("count", rows.size()));

    Map<String, Object> out = new LinkedHashMap<>();
    out.put("count", rows.size());
    out.put("alerts", rows);
    return out;
  }

  // ------------------------------------------------------------------ shared output

  /** The uncertainty-bearing header every tool answer starts with (CLAUDE.md §2.2). */
  private static Map<String, Object> health(AppraisalView view) {
    Map<String, Object> out = new LinkedHashMap<>();
    out.put("vin", view.vin());
    out.put("synthetic", view.synthetic());
    out.put("appraisal_id", view.id().toString());
    out.put("computed_at", view.createdAt());
    out.put("model_version", view.modelVersion());
    out.put("soh_mean", view.sohMean());
    out.put("sigma", view.sohSigma());
    Map<String, Object> ci = new LinkedHashMap<>();
    ci.put("low", view.ciLow());
    ci.put("high", view.ciHigh());
    out.put("ci90", ci);
    out.put(
        "lcb",
        view.payload().path("fusion").path("lcb").isNumber()
            ? view.payload().path("fusion").path("lcb").asDouble()
            : null);
    out.put("flags", view.flags());
    return out;
  }

  /**
   * The latest stored appraisal, or a fresh one when the vehicle has never been appraised. An
   * orchestrator asks "what is this car's battery worth today", so a missing appraisal must be
   * computed rather than answered with 404.
   */
  private AppraisalView latestOrNew(String vin, String agent) {
    try {
      return appraisals.latest(vin);
    } catch (NotFoundException ex) {
      return appraisals.appraise(vin, agent);
    }
  }

  private void audit(String agent, String tool, String vin, Map<String, Object> details) {
    details.put("tool", tool);
    if (vin != null) {
      details.put("vin", vin);
    }
    auditService.record(agent, AuditAction.AGENT_TOOL_INVOCATION, "AGENT_TOOL", tool, details);
  }

  private static Map<String, Object> details(String key, Object value) {
    Map<String, Object> details = new LinkedHashMap<>();
    details.put(key, value);
    return details;
  }

  private static Double num(JsonNode node, String field) {
    return node.path(field).isNumber() ? node.path(field).asDouble() : null;
  }

  private static String text(JsonNode node) {
    return node == null || node.isMissingNode() || node.isNull() ? null : node.asText();
  }

  private static List<String> textList(JsonNode node) {
    List<String> values = new ArrayList<>();
    if (node != null && node.isArray()) {
      node.forEach(value -> values.add(value.asText()));
    }
    return values;
  }

  private static BigDecimal round(double value, int scale) {
    return BigDecimal.valueOf(value).setScale(scale, RoundingMode.HALF_UP);
  }
}
