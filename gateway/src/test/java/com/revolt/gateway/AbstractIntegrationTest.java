package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.tomakehurst.wiremock.WireMockServer;
import com.github.tomakehurst.wiremock.core.WireMockConfiguration;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.appraisal.AppraisalRepository;
import com.revolt.gateway.audit.AuditLogRepository;
import com.revolt.gateway.certificate.CertificateRepository;
import com.revolt.gateway.certificate.CustomerLinkRepository;
import com.revolt.gateway.config.JwtProperties;
import com.revolt.gateway.evidence.EvidenceRepository;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.user.UserRepository;
import com.revolt.gateway.vehicle.VehicleRepository;
import java.util.Map;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.containers.PostgreSQLContainer;

/**
 * Base for the gateway integration tests: one PostgreSQL 16 container (the same image the compose
 * stack runs) started once per JVM and shared by every test class, and the real Flyway migration
 * and Hibernate validation — no H2 substitute, no ddl-auto.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
public abstract class AbstractIntegrationTest {

  protected static final String ADMIN_EMAIL = "admin@test.local";
  protected static final String ADMIN_PASSWORD = "admin-password";
  protected static final String MANAGER_EMAIL = "manager@test.local";
  protected static final String MANAGER_PASSWORD = "manager-password";
  protected static final String APPRAISER_EMAIL = "appraiser@test.local";
  protected static final String APPRAISER_PASSWORD = "appraiser-password";

  static final PostgreSQLContainer<?> POSTGRES =
      new PostgreSQLContainer<>("postgres:16-alpine")
          .withDatabaseName("revolt_test")
          .withUsername("revolt")
          .withPassword("revolt");

  /** The ml-service stand-in on the port application-test.yml points at. */
  protected static final WireMockServer ML =
      new WireMockServer(WireMockConfiguration.options().port(18081));

  static {
    POSTGRES.start();
    ML.start();
    Runtime.getRuntime().addShutdownHook(new Thread(ML::stop));
  }

  @DynamicPropertySource
  static void datasourceProperties(DynamicPropertyRegistry registry) {
    registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
    registry.add("spring.datasource.username", POSTGRES::getUsername);
    registry.add("spring.datasource.password", POSTGRES::getPassword);
  }

  @org.junit.jupiter.api.AfterEach
  void resetMlStubs() {
    ML.resetAll();
  }

  @Autowired protected MockMvc mvc;
  @Autowired protected ObjectMapper objectMapper;
  @Autowired protected JwtProperties jwtProperties;
  @Autowired protected UserRepository users;
  @Autowired protected VehicleRepository vehicles;
  @Autowired protected EvidenceRepository evidence;
  @Autowired protected AuditLogRepository auditLogs;
  @Autowired protected AppraisalRepository appraisals;
  @Autowired protected AlertRepository alerts;
  @Autowired protected TimelineStateRepository timelines;
  @Autowired protected CertificateRepository certificates;
  @Autowired protected CustomerLinkRepository customerLinks;

  /** Logs in through the real endpoint and returns the access token. */
  protected String accessToken(String email, String password) throws Exception {
    String body =
        mvc.perform(
                post("/api/auth/login")
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(
                        objectMapper.writeValueAsString(
                            Map.of("email", email, "password", password))))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();
    return objectMapper.readTree(body).get("accessToken").asText();
  }

  protected static String bearer(String token) {
    return "Bearer " + token;
  }

  /** Registers a vehicle with an inline Tesla Model 3 catalogue row and returns its VIN. */
  protected String createVehicle(String vin, int modelYear) throws Exception {
    Map<String, Object> model = new java.util.LinkedHashMap<>();
    model.put("make", "Tesla");
    model.put("model", "Model 3");
    model.put("yearFrom", 2017);
    model.put("yearTo", 2025);
    model.put("usableKwh", 60.0);
    model.put("chemistry", "LFP");
    model.put("warrantyYears", 8);
    model.put("warrantyMiles", 120000);
    model.put("warrantySohFloorPct", 70.0);
    model.put("msrpUsd", 40000.0);
    model.put("packReplacementCostUsd", 12800.0);
    model.put("source", "test catalogue (assumption)");

    Map<String, Object> body = new java.util.LinkedHashMap<>();
    body.put("vin", vin);
    body.put("modelYear", modelYear);
    body.put("odometerMiles", 28450);
    body.put("climateZone", "MILD");
    body.put("inServiceDate", java.time.LocalDate.now().minusYears(3).toString());
    body.put("synthetic", true);
    body.put("evModel", model);

    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);
    mvc.perform(
            post("/api/vehicles")
                .header("Authorization", bearer(token))
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(body)))
        .andExpect(status().isCreated());
    return vin;
  }
}
