package com.revolt.gateway;

import static com.github.tomakehurst.wiremock.client.WireMock.aResponse;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.asyncDispatch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.request;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MvcResult;

/** Explanations and the read-only copilot through the gateway (CLAUDE.md §2 rule 5, §15). */
class ExplainAndCopilotTest extends AbstractIntegrationTest {

  private static final ObjectMapper JSON = new ObjectMapper();

  @Test
  void explainStoresTheTextAndTheGuardrailFlagAndAuditsIt() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910501"), 2023);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "CPO", 94.8, 1.2, 20336.0), 20000.0);
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);

    mvc.perform(post("/api/vehicles/" + vin + "/appraisals").header("Authorization", bearer(token)))
        .andExpect(status().isOk());
    Appraisal appraisal = appraisals.findByVehicleVinOrderByCreatedAtDesc(vin).get(0);

    ML.stubFor(
        com.github.tomakehurst.wiremock.client.WireMock.post(urlEqualTo("/v1/explain"))
            .willReturn(
                aResponse()
                    .withStatus(200)
                    .withHeader("Content-Type", "application/json")
                    .withBody(
                        """
                        {"text":"The offer is $20,336 because the battery scores 94.8%.",
                         "provider":"none","model":"template","audience":"appraiser",
                         "guardrail_triggered":true,"cached":false,"prompt_version":"abc123"}
                        """)));

    mvc.perform(
            post("/api/appraisals/" + appraisal.getId() + "/explain?audience=appraiser")
                .header("Authorization", bearer(token)))
        .andExpect(status().isOk())
        .andExpect(
            jsonPath("$.text").value("The offer is $20,336 because the battery scores 94.8%."))
        .andExpect(jsonPath("$.guardrailTriggered").value(true))
        .andExpect(jsonPath("$.provider").value("none"))
        .andExpect(jsonPath("$.promptVersion").value("abc123"));

    Appraisal stored = appraisals.findById(appraisal.getId()).orElseThrow();
    assertThat(stored.getExplanationText()).contains("$20,336");
    assertThat(stored.isExplanationGuardrailTriggered()).isTrue();
    assertThat(auditLogs.findAll())
        .anyMatch(
            entry ->
                entry.getAction() == AuditAction.EXPLAIN
                    && entry.getEntityId().equals(appraisal.getId().toString()));

    // A missing or broken model must not break the page: an ml failure is a problem+json 503.
    ML.stubFor(
        com.github.tomakehurst.wiremock.client.WireMock.post(urlEqualTo("/v1/explain"))
            .willReturn(aResponse().withStatus(500)));
    mvc.perform(
            post("/api/appraisals/" + appraisal.getId() + "/explain")
                .header("Authorization", bearer(token)))
        .andExpect(status().is5xxServerError());
  }

  @Test
  void copilotForwardsTheMlServiceEventsAsSse() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF910502"), 2022);
    String token = accessToken(APPRAISER_EMAIL, APPRAISER_PASSWORD);
    ML.stubFor(
        com.github.tomakehurst.wiremock.client.WireMock.post(urlEqualTo("/v1/copilot/chat"))
            .willReturn(
                aResponse()
                    .withStatus(200)
                    .withHeader("Content-Type", "text/event-stream")
                    .withBody(
                        """
                        event: delta
                        data: {"text":"The offer is below book "}

                        event: delta
                        data: {"text":"because the battery score is 94.8%."}

                        event: done
                        data: {"text":"The offer is below book because the battery score is 94.8%.","guardrail_triggered":false,"read_only":true}

                        """)));

    String body =
        JSON.writeValueAsString(
            Map.of(
                "vin",
                vin,
                "messages",
                List.of(Map.of("role", "user", "content", "Why is the offer below book?"))));

    MvcResult started =
        mvc.perform(
                post("/api/copilot/chat")
                    .header("Authorization", bearer(token))
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(body))
            .andExpect(request().asyncStarted())
            .andReturn();

    mvc.perform(asyncDispatch(started)).andExpect(status().isOk());

    String stream = started.getResponse().getContentAsString();
    assertThat(stream).contains("event:delta").contains("read_only").contains("94.8%");
  }

  @Test
  void copilotRequiresAuthentication() throws Exception {
    mvc.perform(
            post("/api/copilot/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"vin\":\"5YJ3EA1S0PF910403\",\"messages\":[]}"))
        .andExpect(status().isUnauthorized());
  }
}
