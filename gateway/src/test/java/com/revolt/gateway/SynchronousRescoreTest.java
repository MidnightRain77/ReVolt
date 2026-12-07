package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import org.junit.jupiter.api.Test;

/**
 * With {@code EVENTS_ENABLED=false} an evidence upload takes the same re-score path in-process, so
 * the appraisal exists before the request returns — no broker involved (CLAUDE.md §10).
 */
class SynchronousRescoreTest extends AbstractIntegrationTest {

  @Test
  void evidenceIsRescoredSynchronouslyWithoutABroker() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF920201"), 2023);
    MlStubs.stubAppraisal(
        ML, MlStubs.appraisal(vin, "CPO", 95.1, 0.9, 21000.0, "WARRANTY_WINDOW"), 20000.0);
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    mvc.perform(
            post("/api/vehicles/" + vin + "/evidence")
                .header("Authorization", bearer(token))
                .contentType("application/json")
                .content(
                    """
                    {"type":"OBD_SNAPSHOT","sourceLabel":"test","payload":{"soce_pct":95.1}}
                    """))
        .andExpect(status().isCreated());

    // No Kafka, no waiting: the after-commit callback already re-scored the vehicle.
    assertThat(appraisals.findByVehicleVinOrderByCreatedAtDesc(vin))
        .hasSize(1)
        .allMatch(appraisal -> appraisal.getRoute().name().equals("CPO"));
    assertThat(alerts.findByVehicleVinOrderByCreatedAtDesc(vin)).hasSize(1);
  }
}
