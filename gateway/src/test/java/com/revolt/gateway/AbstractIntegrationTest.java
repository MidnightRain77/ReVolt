package com.revolt.gateway;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.audit.AuditLogRepository;
import com.revolt.gateway.config.JwtProperties;
import com.revolt.gateway.evidence.EvidenceRepository;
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

  static {
    POSTGRES.start();
  }

  @DynamicPropertySource
  static void datasourceProperties(DynamicPropertyRegistry registry) {
    registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
    registry.add("spring.datasource.username", POSTGRES::getUsername);
    registry.add("spring.datasource.password", POSTGRES::getPassword);
  }

  @Autowired protected MockMvc mvc;
  @Autowired protected ObjectMapper objectMapper;
  @Autowired protected JwtProperties jwtProperties;
  @Autowired protected UserRepository users;
  @Autowired protected VehicleRepository vehicles;
  @Autowired protected EvidenceRepository evidence;
  @Autowired protected AuditLogRepository auditLogs;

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
}
