package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditLog;
import com.revolt.gateway.support.TestVins;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

/** CLAUDE.md §13: login, vehicle create and evidence create are audited with actor and entity. */
class AuditLogTest extends AbstractIntegrationTest {

  @Test
  void loginIsAuditedForSuccessAndFailure() throws Exception {
    accessToken(ADMIN_EMAIL, ADMIN_PASSWORD);

    mvc.perform(
            post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("email", ADMIN_EMAIL, "password", "wrong-password"))))
        .andExpect(status().isUnauthorized());

    List<AuditLog> logins = auditLogs.findByActionOrderByAtDesc(AuditAction.LOGIN);
    assertThat(logins).anyMatch(row -> row.getActor().equals(ADMIN_EMAIL));
    assertThat(logins.get(0).getEntity()).isEqualTo("USER");
    assertThat(logins.get(0).getDetails().get("ip")).isNotNull();

    List<AuditLog> failures = auditLogs.findByActionOrderByAtDesc(AuditAction.LOGIN_FAILED);
    assertThat(failures).anyMatch(row -> row.getActor().equals(ADMIN_EMAIL));
  }

  @Test
  void vehicleAndEvidenceCreationAreAudited() throws Exception {
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    String vin = TestVins.valid("5YJ3EA1S0PF903301");

    String created =
        mvc.perform(
                post("/api/vehicles")
                    .header("Authorization", bearer(token))
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(objectMapper.writeValueAsString(VehicleApiTest.vehicle(vin))))
            .andExpect(status().isCreated())
            .andReturn()
            .getResponse()
            .getContentAsString();
    String vehicleId = objectMapper.readTree(created).get("id").asText();

    List<AuditLog> vehicleRows =
        auditLogs.findByEntityAndEntityIdOrderByAtDesc("VEHICLE", vehicleId);
    assertThat(vehicleRows).hasSize(1);
    assertThat(vehicleRows.get(0).getAction()).isEqualTo(AuditAction.VEHICLE_CREATE);
    assertThat(vehicleRows.get(0).getActor()).isEqualTo(MANAGER_EMAIL);
    assertThat(vehicleRows.get(0).getDetails().get("vin").asText()).isEqualTo(vin);

    String evidenceBody =
        mvc.perform(
                post("/api/vehicles/{vin}/evidence", vin)
                    .header("Authorization", bearer(token))
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(
                        objectMapper.writeValueAsString(
                            Map.of("type", "PARTNER_SCORE", "payload", Map.of("score_pct", 88.4)))))
            .andExpect(status().isCreated())
            .andReturn()
            .getResponse()
            .getContentAsString();
    String evidenceId = objectMapper.readTree(evidenceBody).get("id").asText();

    List<AuditLog> evidenceRows =
        auditLogs.findByEntityAndEntityIdOrderByAtDesc("EVIDENCE", evidenceId);
    assertThat(evidenceRows).hasSize(1);
    assertThat(evidenceRows.get(0).getAction()).isEqualTo(AuditAction.EVIDENCE_CREATE);
    assertThat(evidenceRows.get(0).getActor()).isEqualTo(MANAGER_EMAIL);
    assertThat(evidenceRows.get(0).getDetails().get("tier").asText()).isEqualTo("A");
  }
}
