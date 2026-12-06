package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.evidence.Evidence;
import com.revolt.gateway.support.TestVins;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;

/** {@code POST /api/vehicles/{vin}/evidence} (CLAUDE.md §10, §13). */
class EvidenceApiTest extends AbstractIntegrationTest {

  @Test
  void jsonObdSnapshotIsStoredAsTierA() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902201");

    Map<String, Object> payload = new LinkedHashMap<>();
    payload.put("soce_pct", 95.7);
    payload.put("cell_voltages_v", List.of(3.6982, 3.7016, 3.7005));
    payload.put("pack_temp_c", 24.1);

    mvc.perform(
            post("/api/vehicles/{vin}/evidence", vin)
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of(
                            "type", "OBD_SNAPSHOT",
                            "payload", payload,
                            "sourceLabel", "OBD-II dongle",
                            "capturedAt", "2026-11-18T09:30:00Z"))))
        .andExpect(status().isCreated())
        .andExpect(jsonPath("$.tier").value("A"))
        .andExpect(jsonPath("$.type").value("OBD_SNAPSHOT"))
        .andExpect(jsonPath("$.sourceLabel").value("OBD-II dongle"))
        .andExpect(jsonPath("$.rowCount").doesNotExist());

    List<Evidence> stored = evidence.findByVehicleVinOrderByCapturedAtDesc(vin);
    assertThat(stored).hasSize(1);
    assertThat(stored.get(0).getPayload().get("soce_pct").asDouble()).isEqualTo(95.7);
    assertThat(stored.get(0).getCreatedBy()).isEqualTo(APPRAISER_EMAIL);
  }

  @Test
  void csvUploadAcceptsTheDemoFileAndComputesDeltaSoc() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902202");

    MockMultipartFile file =
        new MockMultipartFile(
            "file",
            "car2_charging.csv",
            "text/csv",
            new ClassPathResource("car2_charging.csv").getInputStream());

    mvc.perform(
            multipart("/api/vehicles/{vin}/evidence", vin)
                .file(file)
                .param("source_label", "customer upload")
                .param("captured_at", "2026-09-01")
                .header("Authorization", bearer(token)))
        .andExpect(status().isCreated())
        .andExpect(jsonPath("$.type").value("CHARGE_SESSIONS"))
        .andExpect(jsonPath("$.tier").value("B"))
        .andExpect(jsonPath("$.rowCount").value(12))
        .andExpect(jsonPath("$.sourceLabel").value("customer upload"));

    Evidence stored = evidence.findByVehicleVinOrderByCapturedAtDesc(vin).get(0);
    assertThat(stored.getPayload().get("row_count").asInt()).isEqualTo(12);
    assertThat(stored.getPayload().get("sessions")).hasSize(12);
    var first = stored.getPayload().get("sessions").get(0);
    assertThat(first.get("session_id").asText()).isEqualTo("car2-s01");
    assertThat(first.get("delta_soc_pct").asDouble()).isEqualTo(41.8);
    assertThat(stored.getCapturedAt().toString()).isEqualTo("2026-09-01T00:00:00Z");
  }

  @Test
  void malformedCsvReturns400WithOneErrorPerBadRow() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902203");

    String csv =
        """
        session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c
        s1,2025-01-01,60.0,40.0,20.0,AC,20.0
        s2,2025-01-02,10.0,50.0,-5.0,XYZ,
        """;
    MockMultipartFile file =
        new MockMultipartFile("file", "bad.csv", "text/csv", csv.getBytes(StandardCharsets.UTF_8));

    mvc.perform(
            multipart("/api/vehicles/{vin}/evidence", vin)
                .file(file)
                .header("Authorization", bearer(token)))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
        .andExpect(jsonPath("$.errors.length()").value(3))
        .andExpect(jsonPath("$.errors[?(@.row == 2 && @.field == 'soc_end')]").exists())
        .andExpect(jsonPath("$.errors[?(@.row == 3 && @.field == 'kwh_grid')]").exists())
        .andExpect(jsonPath("$.errors[?(@.row == 3 && @.field == 'charger_type')]").exists());

    assertThat(evidence.findByVehicleVinOrderByCapturedAtDesc(vin)).isEmpty();
  }

  @Test
  void csvWithWrongHeaderIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902204");

    MockMultipartFile file =
        new MockMultipartFile(
            "file",
            "bad-header.csv",
            "text/csv",
            "soc_start,soc_end\n10,80\n".getBytes(StandardCharsets.UTF_8));

    mvc.perform(
            multipart("/api/vehicles/{vin}/evidence", vin)
                .file(file)
                .header("Authorization", bearer(token)))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.errors[?(@.field == 'session_id')]").exists());
  }

  @Test
  void chargeSessionsViaJsonAreRejectedWithAHint() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902205");

    mvc.perform(
            post("/api/vehicles/{vin}/evidence", vin)
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of(
                            "type", "CHARGE_SESSIONS", "payload", Map.of("sessions", List.of())))))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("multipart")));
  }

  @Test
  void outOfRangeObdPayloadIs400() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    String vin = registerVehicle(token, "5YJ3EA1S0PF902206");

    mvc.perform(
            post("/api/vehicles/{vin}/evidence", vin)
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("type", "OBD_SNAPSHOT", "payload", Map.of("soce_pct", 150)))))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.errors[0].field").value("soce_pct"));
  }

  @Test
  void evidenceForUnknownVehicleIs404() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(
            post("/api/vehicles/{vin}/evidence", TestVins.valid("5YJ3EA1S0PF902299"))
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("type", "OBD_SNAPSHOT", "payload", Map.of("soce_pct", 95.0)))))
        .andExpect(status().isNotFound());
  }

  private String registerVehicle(String token, String template) throws Exception {
    String vin = TestVins.valid(template);
    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(VehicleApiTest.vehicle(vin))))
        .andExpect(status().isCreated());
    return vin;
  }
}
