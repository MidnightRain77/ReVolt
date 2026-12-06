package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.support.TestVins;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

/** {@code GET/POST /api/vehicles} (CLAUDE.md §10, §13). */
class VehicleApiTest extends AbstractIntegrationTest {

  @Test
  void createReturnsCreatedWithLocationAndInlineCatalogue() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = TestVins.valid("5YJ3EA1S0PF901201");

    Map<String, Object> body = vehicle(vin);
    body.put("evModel", evModel());

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(body)))
        .andExpect(status().isCreated())
        .andExpect(header().string("Location", "/api/vehicles/" + vin))
        .andExpect(jsonPath("$.vin").value(vin))
        .andExpect(jsonPath("$.evModel.make").value("Tesla"))
        .andExpect(jsonPath("$.evModel.chemistry").value("LFP"))
        .andExpect(jsonPath("$.synthetic").value(true));

    assertThat(vehicles.findByVin(vin)).isPresent();
  }

  @Test
  void vinWithBadCheckDigitIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String valid = TestVins.valid("5YJ3EA1S0PF901202");
    String bad = valid.substring(0, 8) + (valid.charAt(8) == '0' ? '1' : '0') + valid.substring(9);

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(vehicle(bad))))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
        .andExpect(jsonPath("$.errors[0].field").value("vin"))
        .andExpect(
            jsonPath("$.errors[0].message")
                .value(org.hamcrest.Matchers.containsString("check digit")));
  }

  @Test
  void vinWithIllegalCharactersIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(vehicle("5YJ3EA1S8PF9012O1"))))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.errors[0].field").value("vin"));
  }

  @Test
  void duplicateVinIs409() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = TestVins.valid("5YJ3EA1S0PF901203");
    String payload = objectMapper.writeValueAsString(vehicle(vin));

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(payload))
        .andExpect(status().isCreated());

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(payload))
        .andExpect(status().isConflict())
        .andExpect(jsonPath("$.code").value("CONFLICT"));
  }

  @Test
  void getByVinIsCaseInsensitiveAndListContainsIt() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = TestVins.valid("5YJ3EA1S0PF901204");

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(vehicle(vin))))
        .andExpect(status().isCreated());

    mvc.perform(
            get("/api/vehicles/{vin}", vin.toLowerCase()).header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.vin").value(vin));

    String list =
        mvc.perform(get("/api/vehicles").header("Authorization", bearer(token)))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();
    assertThat(list).contains(vin);
  }

  @Test
  void unknownVinIs404() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(
            get("/api/vehicles/{vin}", TestVins.valid("5YJ3EA1S0PF901299"))
                .header("Authorization", bearer(token)))
        .andExpect(status().isNotFound())
        .andExpect(jsonPath("$.code").value("NOT_FOUND"));
  }

  @Test
  void packReplacementBeforeInServiceDateIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    Map<String, Object> body = vehicle(TestVins.valid("5YJ3EA1S0PF901205"));
    body.put("inServiceDate", "2023-03-01");
    body.put("packReplacedOn", "2022-01-01");

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(body)))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.code").value("BAD_REQUEST"));
  }

  @Test
  void missingVinIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    Map<String, Object> body = vehicle(TestVins.valid("5YJ3EA1S0PF901206"));
    body.remove("vin");

    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(body)))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.errors[0].field").value("vin"));
  }

  static Map<String, Object> vehicle(String vin) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("vin", vin);
    body.put("modelYear", 2023);
    body.put("odometerMiles", 28450);
    body.put("climateZone", "MILD");
    body.put("inServiceDate", "2023-03-01");
    body.put("synthetic", true);
    return body;
  }

  static Map<String, Object> evModel() {
    Map<String, Object> model = new LinkedHashMap<>();
    model.put("make", "Tesla");
    model.put("model", "Model 3");
    model.put("yearFrom", 2023);
    model.put("usableKwh", 60.0);
    model.put("chemistry", "LFP");
    model.put("warrantyYears", 8);
    model.put("warrantyMiles", 120000);
    model.put("warrantySohFloorPct", 70.0);
    model.put("msrpUsd", 40000.0);
    model.put("packReplacementCostUsd", 12800.0);
    model.put("source", "demo reference — assumption, verify");
    return model;
  }
}
