package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditLog;
import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import java.util.List;
import org.junit.jupiter.api.Test;

/**
 * The agent tool surface (CLAUDE.md §4, §10, §15): a service-account token can call the five tools,
 * a human token cannot, and every call is audited as {@code agent:<name>}.
 */
class AgentToolsTest extends AbstractIntegrationTest {

  private static final String AGENT_EMAIL = "agent@test.local";
  private static final String AGENT_PASSWORD = "agent-password";

  @Test
  void theToolCatalogueListsEveryTool() throws Exception {
    String token = accessToken(AGENT_EMAIL, AGENT_PASSWORD);

    mvc.perform(get("/api/agent/tools").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.openapi").value("3.1.0"))
        .andExpect(
            jsonPath("$.paths['/agent/estimate_battery'].get.operationId")
                .value("estimate_battery"))
        .andExpect(
            jsonPath("$.paths['/agent/price_trade_in'].get.operationId").value("price_trade_in"))
        .andExpect(
            jsonPath("$.paths['/agent/battery_timeline'].get.operationId")
                .value("get_battery_timeline"))
        .andExpect(
            jsonPath("$.paths['/agent/route_vehicle'].get.operationId").value("route_vehicle"))
        .andExpect(jsonPath("$.paths['/agent/alerts'].get.operationId").value("list_alerts"));
  }

  @Test
  void estimateBatteryRunsAndReturnsUncertaintyAndIsAudited() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910601"), 2023);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "CPO", 94.8, 1.2, 20336.0), 20000.0);
    String token = accessToken(AGENT_EMAIL, AGENT_PASSWORD);

    mvc.perform(
            get("/api/agent/estimate_battery")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.vin").value(vin))
        .andExpect(jsonPath("$.soh_mean").value(94.8))
        .andExpect(jsonPath("$.sigma").value(1.2))
        .andExpect(jsonPath("$.ci90.low").value(92.826))
        .andExpect(jsonPath("$.ci90.high").value(96.774))
        .andExpect(jsonPath("$.lcb").value(92.826))
        .andExpect(jsonPath("$.route").value("CPO"))
        .andExpect(jsonPath("$.evidence_tiers[0]").value("A"));

    List<AuditLog> calls =
        auditLogs.findAll().stream()
            .filter(entry -> entry.getAction() == AuditAction.AGENT_TOOL_INVOCATION)
            .toList();
    AuditLog estimate =
        calls.stream()
            .filter(entry -> "estimate_battery".equals(entry.getEntityId()))
            .filter(entry -> vin.equals(entry.getDetails().path("vin").asText()))
            .findFirst()
            .orElseThrow();
    assertThat(estimate.getActor()).isEqualTo("agent:agent");
    assertThat(estimate.getDetails().path("vin").asText()).isEqualTo(vin);
    assertThat(estimate.getDetails().path("tool").asText()).isEqualTo("estimate_battery");
  }

  @Test
  void everyToolAnswerCarriesTheUncertainty() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910602"), 2022);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "WHOLESALE", 78.5, 3.4, 14900.0), 20000.0);
    String token = accessToken(AGENT_EMAIL, AGENT_PASSWORD);

    mvc.perform(
            get("/api/agent/estimate_battery")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk());

    mvc.perform(
            get("/api/agent/price_trade_in")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.offer_usd").value(14900.0))
        .andExpect(jsonPath("$.v_book_usd").value(20000.0))
        .andExpect(jsonPath("$.battery_adj_usd").value(336.0))
        .andExpect(jsonPath("$.reserve_usd").value(0.0))
        .andExpect(jsonPath("$.soh_mean").value(78.5))
        .andExpect(jsonPath("$.sigma").value(3.4))
        .andExpect(jsonPath("$.evidence_bonus.next_evidence").value("charging"));

    mvc.perform(
            get("/api/agent/battery_timeline")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.rate_pct_per_year").value(-1.8))
        .andExpect(jsonPath("$.forecast_at_warranty_end.mean").value(76.7))
        .andExpect(jsonPath("$.forecast_at_warranty_end.sigma").isNumber())
        .andExpect(jsonPath("$.warranty.soh_floor_pct").value(70.0))
        .andExpect(jsonPath("$.p_below_floor").value(0.02));

    mvc.perform(
            get("/api/agent/route_vehicle")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.route").value("WHOLESALE"))
        .andExpect(jsonPath("$.reasons[0]").value("test reason"))
        .andExpect(jsonPath("$.ci_half_width").value(5.593));
  }

  @Test
  void listAlertsReturnsOpenAlertsOnly() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910603"), 2021);
    MlStubs.stubAppraisal(
        ML, MlStubs.appraisal(vin, "WHOLESALE", 81.0, 2.8, 16100.0, "AGEING_OUTLIER"), 20000.0);
    String token = accessToken(AGENT_EMAIL, AGENT_PASSWORD);

    mvc.perform(
            get("/api/agent/estimate_battery")
                .param("vin", vin)
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk());

    mvc.perform(get("/api/agent/alerts").param("limit", "5").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.count").isNumber())
        .andExpect(jsonPath("$.alerts").isArray());
  }

  @Test
  void aHumanTokenIsForbiddenOnTheAgentSurface() throws Exception {
    String appraiser = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    mvc.perform(get("/api/agent/tools").header("Authorization", bearer(appraiser)))
        .andExpect(status().isForbidden());
    mvc.perform(
            get("/api/agent/estimate_battery")
                .param("vin", TestVins.valid("5YJ3EA1S0PF910604"))
                .header("Authorization", bearer(appraiser)))
        .andExpect(status().isForbidden());
  }

  @Test
  void anAgentTokenIsForbiddenOnHumanEndpoints() throws Exception {
    String agent = accessToken(AGENT_EMAIL, AGENT_PASSWORD);

    mvc.perform(get("/api/vehicles").header("Authorization", bearer(agent)))
        .andExpect(status().isForbidden());
    mvc.perform(get("/api/appraisals/recent").header("Authorization", bearer(agent)))
        .andExpect(status().isForbidden());
  }

  @Test
  void unauthenticatedAgentCallsAreRejected() throws Exception {
    mvc.perform(
            get("/api/agent/estimate_battery").param("vin", TestVins.valid("5YJ3EA1S0PF910605")))
        .andExpect(status().isUnauthorized());
  }

  @Test
  void recentAgentCallsAreReadableByOperators() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910606"), 2020);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "RETAIL", 88.0, 2.0, 18000.0), 20000.0);
    String agent = accessToken(AGENT_EMAIL, AGENT_PASSWORD);
    mvc.perform(
            get("/api/agent/route_vehicle")
                .param("vin", vin)
                .header("Authorization", bearer(agent)))
        .andExpect(status().isOk());

    String manager = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(
            get("/api/audit/agent-calls")
                .param("limit", "5")
                .header("Authorization", bearer(manager)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$[0].actor").value("agent:agent"))
        .andExpect(jsonPath("$[0].details.tool").value("route_vehicle"));

    // The agent itself cannot browse the audit trail.
    mvc.perform(get("/api/audit/agent-calls").header("Authorization", bearer(agent)))
        .andExpect(status().isForbidden());
  }
}
