package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import org.junit.jupiter.api.Test;

/** Dashboard RBAC and aggregates (CLAUDE.md §10, §13). */
class DashboardRbacTest extends AbstractIntegrationTest {

  @Test
  void appraiserCannotReadThePortfolio() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(get("/api/dashboard/portfolio").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden())
        .andExpect(jsonPath("$.code").value("FORBIDDEN"));
  }

  @Test
  void managerSeesRoutesAndEnergySplit() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910401"), 2023);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "SECOND_LIFE", 71.0, 1.5, 15000.0), 20000.0);
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isOk());

    mvc.perform(get("/api/dashboard/portfolio").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.vehicles").isNumber())
        .andExpect(jsonPath("$.routeCounts.SECOND_LIFE").value(1))
        .andExpect(jsonPath("$.kwhSecondLife").isNumber())
        .andExpect(jsonPath("$.topRisks").isArray());

    mvc.perform(get("/api/dashboard/inventory").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$[0].vin").value(vin))
        .andExpect(jsonPath("$[0].model").isNotEmpty())
        .andExpect(jsonPath("$[0].sohMean").isNumber())
        .andExpect(jsonPath("$[0].ciLow").isNumber())
        .andExpect(jsonPath("$[0].route").value("SECOND_LIFE"))
        .andExpect(jsonPath("$[0].openAlerts").isNumber());
  }

  @Test
  void appraiserCannotReadTheInventory() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(get("/api/dashboard/inventory").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden());
  }
}
