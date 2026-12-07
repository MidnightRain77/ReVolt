package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.support.TestVins;
import org.junit.jupiter.api.Test;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/** When the compute service is unreachable the gateway answers a problem+json 503 (§4, §10). */
class MlUnavailableTest extends AbstractIntegrationTest {

  @DynamicPropertySource
  static void unreachableMl(DynamicPropertyRegistry registry) {
    registry.add("revolt.ml.base-url", () -> "http://127.0.0.1:18099");
  }

  @Test
  void appraisingWithTheMlServiceDownReturns503() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910301"), 2023);
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);

    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isServiceUnavailable())
        .andExpect(jsonPath("$.code").value("ML_UNAVAILABLE"));
  }
}
