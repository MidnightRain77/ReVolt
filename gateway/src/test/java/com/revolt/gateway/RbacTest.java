package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.support.TestVins;
import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

/** RBAC from CLAUDE.md §13, enforced with method security. */
class RbacTest extends AbstractIntegrationTest {

  @Test
  void appraiserCannotReadAdminUsers() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(get("/api/admin/users").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden())
        .andExpect(jsonPath("$.code").value("FORBIDDEN"));
  }

  @Test
  void managerCannotReadAdminUsers() throws Exception {
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(get("/api/admin/users").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden());
  }

  @Test
  void adminCanReadAdminUsersAndDemoStatus() throws Exception {
    String token = accessToken(ADMIN_EMAIL, ADMIN_PASSWORD);
    mvc.perform(get("/api/admin/users").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        // admin, manager, appraiser and the AGENT service account (CLAUDE.md §15).
        .andExpect(jsonPath("$.length()").value(4))
        .andExpect(jsonPath("$[?(@.role == 'ADMIN')]").exists())
        .andExpect(jsonPath("$[?(@.role == 'AGENT')]").exists());

    mvc.perform(get("/api/admin/demo/status").header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.demoMode").value(true));
  }

  @Test
  void appraiserCanCreateVehicles() throws Exception {
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(vehicle(TestVins.valid("5YJ3EA1S0PF900101")))))
        .andExpect(status().isCreated());
  }

  @Test
  void managerCanCreateVehiclesAndSeeAdminOnlyIsDenied() throws Exception {
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(vehicle(TestVins.valid("5YJ3EA1S0PF900102")))))
        .andExpect(status().isCreated());

    mvc.perform(get("/api/admin/users").header("Authorization", bearer(token)))
        .andExpect(status().isForbidden());
  }

  @Test
  void anonymousCannotCreateVehicles() throws Exception {
    mvc.perform(
            post("/api/vehicles")
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(vehicle(TestVins.valid("5YJ3EA1S0PF900103")))))
        .andExpect(status().isUnauthorized());
  }

  static Map<String, Object> vehicle(String vin) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("vin", vin);
    body.put("modelYear", 2023);
    body.put("odometerMiles", 28450);
    body.put("climateZone", "MILD");
    body.put("inServiceDate", LocalDate.now().minusYears(3).toString());
    body.put("synthetic", true);
    return body;
  }
}
