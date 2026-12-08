package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;

/** The evaluation summary the Impact panel reads (CLAUDE.md §11, §14). */
class EvalSummaryTest extends AbstractIntegrationTest {

  @Test
  void appraiserCannotReadTheEvaluationSummary() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(get("/api/dashboard/eval-summary").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden())
        .andExpect(jsonPath("$.code").value("FORBIDDEN"));
  }

  @Test
  void managerSeesTheHeldOutEvaluation() throws Exception {
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(get("/api/dashboard/eval-summary").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.synthetic").value(true))
        .andExpect(jsonPath("$.dataset.held_out_vehicles").isNumber())
        .andExpect(jsonPath("$.ablation.length()").value(4))
        .andExpect(jsonPath("$.ablation[3].label").value("+ OBD"))
        .andExpect(jsonPath("$.offers.revolt.mae").isNumber())
        .andExpect(jsonPath("$.offers.battery_blind.mae").isNumber())
        .andExpect(jsonPath("$.impact.per_dealership_year.total_benefit_usd").isNumber())
        .andExpect(jsonPath("$.impact.roi.multiple").isNumber());
  }
}
