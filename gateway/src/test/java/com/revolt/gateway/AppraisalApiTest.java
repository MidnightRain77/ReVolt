package com.revolt.gateway;

import static com.github.tomakehurst.wiremock.client.WireMock.containing;
import static com.github.tomakehurst.wiremock.client.WireMock.postRequestedFor;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import org.junit.jupiter.api.Test;

/** The appraisal endpoint end to end, against a WireMock'd ml-service (CLAUDE.md §10). */
class AppraisalApiTest extends AbstractIntegrationTest {

  @Test
  void appraisingStoresTheScoreTimelineAlertsAndAcquisitionLead() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910101"), 2023);
    MlStubs.stubAppraisal(
        ML, MlStubs.appraisal(vin, "CPO", 94.8, 1.2, 20336.0, "ACQUISITION_SIGNAL"), 20000.0);
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);

    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.vin").value(vin))
        .andExpect(jsonPath("$.route").value("CPO"))
        .andExpect(jsonPath("$.sohMean").isNumber())
        .andExpect(jsonPath("$.sohSigma").isNumber())
        .andExpect(jsonPath("$.ciLow").isNumber())
        .andExpect(jsonPath("$.modelVersion").value("rv-test"))
        .andExpect(jsonPath("$.evidenceIds").isArray())
        .andExpect(jsonPath("$.payload.offer.offer_usd").value(20336.0));

    assertThat(appraisals.findByVehicleVinOrderByCreatedAtDesc(vin)).hasSize(1);
    assertThat(alerts.findByVehicleVinOrderByCreatedAtDesc(vin))
        .hasSize(1)
        .allMatch(alert -> alert.getStatus() == AlertStatus.OPEN);
    var vehicle = vehicles.findByVin(vin).orElseThrow();
    assertThat(timelines.findById(vehicle.getId())).isPresent();
    ML.verify(postRequestedFor(urlEqualTo("/api/mock/vehicle-acquisition/leads")));
    // Dates must go over the wire as ISO strings, not Jackson's default [year,month,day] array.
    ML.verify(
        postRequestedFor(urlEqualTo("/v1/appraise"))
            .withRequestBody(containing("\"as_of\":\"20"))
            .withRequestBody(containing("\"in_service_date\":\"20")));
  }

  @Test
  void latestAndTimelineReadBackTheStoredAppraisal() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910102"), 2022);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "WHOLESALE", 86.4, 2.4, 18100.0), 20000.0);
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isOk());

    mvc.perform(
            get("/api/vehicles/" + vin + "/appraisals/latest")
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.route").value("WHOLESALE"));

    mvc.perform(get("/api/vehicles/" + vin + "/timeline").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.vin").value(vin))
        .andExpect(jsonPath("$.soh").isNumber())
        .andExpect(jsonPath("$.forecast.points").isArray())
        .andExpect(jsonPath("$.readings").isArray());
  }

  @Test
  void recentAppraisalsListsTheNewestFirstForTheConsole() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910104"), 2023);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "CPO", 93.1, 1.1, 21000.0), 20000.0);
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isOk());

    mvc.perform(get("/api/appraisals/recent?limit=5").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$[0].vin").value(vin))
        .andExpect(jsonPath("$[0].route").value("CPO"))
        .andExpect(jsonPath("$[0].sohMean").isNumber())
        .andExpect(jsonPath("$[0].ciLow").isNumber())
        .andExpect(jsonPath("$[0].ciHigh").isNumber());

    mvc.perform(get("/api/appraisals/recent")).andExpect(status().isUnauthorized());
  }

  @Test
  void anonymousCannotAppraise() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910103"), 2021);
    mvc.perform(post("/api/vehicles/" + vin + "/appraisals")).andExpect(status().isUnauthorized());
  }
}
