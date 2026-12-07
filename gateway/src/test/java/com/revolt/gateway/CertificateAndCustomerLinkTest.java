package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.common.Hashes;
import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import java.time.Instant;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

/** Certificates, their tamper detection and public customer links (CLAUDE.md §10, §13). */
class CertificateAndCustomerLinkTest extends AbstractIntegrationTest {

  @Autowired private JdbcTemplate jdbc;

  private String appraise(String vin) throws Exception {
    createVehicle(vin, 2023);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "CPO", 94.8, 1.2, 20336.0), 20000.0);
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    String body =
        mvc.perform(
                post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();
    return objectMapper.readTree(body).get("id").asText();
  }

  @Test
  void certificateSignsVerifiesAndDetectsTampering() throws Exception {
    String appraisalId = appraise(TestVins.valid("5YJ3EA1S0PF910201"));
    String manager = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);

    String issued =
        mvc.perform(
                post("/api/appraisals/" + appraisalId + "/certificate")
                    .header("Authorization", bearer(manager)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.signature").isNotEmpty())
            .andExpect(jsonPath("$.payload.vin").isNotEmpty())
            .andExpect(jsonPath("$.qrContent").isNotEmpty())
            .andReturn()
            .getResponse()
            .getContentAsString();
    String certificateId = objectMapper.readTree(issued).get("id").asText();

    mvc.perform(get("/api/public/certificates/" + certificateId + "/verify"))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.status").value("VALID"))
        .andExpect(jsonPath("$.signature").isNotEmpty())
        .andExpect(jsonPath("$.payload.lcb").isNumber());

    // Tamper exactly as an attacker with database access would: change one stored value.
    jdbc.update(
        "UPDATE certificate SET payload = jsonb_set(payload, '{soh_mean}', '99.999'::jsonb) "
            + "WHERE id = ?::uuid",
        certificateId);

    mvc.perform(get("/api/public/certificates/" + certificateId + "/verify"))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.status").value("TAMPERED"));

    jdbc.update("UPDATE certificate SET revoked = true WHERE id = ?::uuid", certificateId);
    mvc.perform(get("/api/public/certificates/" + certificateId + "/verify"))
        .andExpect(jsonPath("$.status").value("REVOKED"));
  }

  @Test
  void appraiserCannotIssueCertificates() throws Exception {
    String appraisalId = appraise(TestVins.valid("5YJ3EA1S0PF910202"));
    String appraiser = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    mvc.perform(
            post("/api/appraisals/" + appraisalId + "/certificate")
                .header("Authorization", bearer(appraiser)))
        .andExpect(status().isForbidden());
  }

  @Test
  void customerLinkIsHashedAndExpires() throws Exception {
    String appraisalId = appraise(TestVins.valid("5YJ3EA1S0PF910203"));
    String appraiser = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    String body =
        mvc.perform(
                post("/api/appraisals/" + appraisalId + "/customer-link")
                    .header("Authorization", bearer(appraiser)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.token").isNotEmpty())
            .andExpect(jsonPath("$.expiresAt").isNotEmpty())
            .andReturn()
            .getResponse()
            .getContentAsString();
    String token = objectMapper.readTree(body).get("token").asText();

    assertThat(customerLinks.findByTokenHash(Hashes.sha256Hex(token))).isPresent();
    assertThat(customerLinks.findByTokenHash(token)).isEmpty();

    mvc.perform(get("/api/public/offer/" + token))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.route").value("CPO"))
        .andExpect(jsonPath("$.model").isNotEmpty())
        .andExpect(jsonPath("$.offerUsd").isNumber());

    var link = customerLinks.findByTokenHash(Hashes.sha256Hex(token)).orElseThrow();
    link.setExpiresAt(Instant.now().minusSeconds(60));
    customerLinks.saveAndFlush(link);

    mvc.perform(get("/api/public/offer/" + token))
        .andExpect(status().isGone())
        .andExpect(jsonPath("$.code").value("LINK_EXPIRED"));
  }

  @Test
  void unknownTokenIsNotFound() throws Exception {
    mvc.perform(get("/api/public/offer/not-a-real-token")).andExpect(status().isNotFound());
  }
}
