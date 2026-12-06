package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.revolt.gateway.user.Role;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.Date;
import java.util.Map;
import java.util.UUID;
import javax.crypto.SecretKey;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

/** Authentication behaviour (CLAUDE.md §13): 15-minute access tokens, 7-day refresh tokens. */
class AuthFlowTest extends AbstractIntegrationTest {

  @Test
  void loginWithSeededAdminReturnsTokenPair() throws Exception {
    mvc.perform(
            post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("email", ADMIN_EMAIL, "password", ADMIN_PASSWORD))))
        .andExpect(status().isOk())
        .andExpect(jsonPath("$.accessToken").isNotEmpty())
        .andExpect(jsonPath("$.refreshToken").isNotEmpty())
        .andExpect(jsonPath("$.tokenType").value("Bearer"))
        .andExpect(jsonPath("$.expiresInSeconds").value(900))
        .andExpect(jsonPath("$.user.email").value(ADMIN_EMAIL))
        .andExpect(jsonPath("$.user.role").value("ADMIN"));
  }

  @Test
  void loginWithWrongPasswordIs401ProblemJson() throws Exception {
    mvc.perform(
            post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("email", ADMIN_EMAIL, "password", "definitely-wrong"))))
        .andExpect(status().isUnauthorized())
        .andExpect(jsonPath("$.code").value("INVALID_CREDENTIALS"));
  }

  @Test
  void loginWithUnknownEmailLooksIdenticalToAWrongPassword() throws Exception {
    mvc.perform(
            post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content(
                    objectMapper.writeValueAsString(
                        Map.of("email", "nobody@test.local", "password", "whatever-password"))))
        .andExpect(status().isUnauthorized())
        .andExpect(jsonPath("$.code").value("INVALID_CREDENTIALS"));
  }

  @Test
  void requestWithoutTokenIs401WithBearerChallenge() throws Exception {
    mvc.perform(get("/api/vehicles"))
        .andExpect(status().isUnauthorized())
        .andExpect(header().string("WWW-Authenticate", "Bearer"))
        .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
  }

  @Test
  void expiredTokenIs401() throws Exception {
    String expired = expiredAccessToken(ADMIN_EMAIL);
    mvc.perform(get("/api/vehicles").header("Authorization", bearer(expired)))
        .andExpect(status().isUnauthorized())
        .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
  }

  @Test
  void tamperedTokenIs401() throws Exception {
    String token = accessToken(ADMIN_EMAIL, ADMIN_PASSWORD);
    String tampered = token.substring(0, token.length() - 3) + "abc";
    mvc.perform(get("/api/vehicles").header("Authorization", bearer(tampered)))
        .andExpect(status().isUnauthorized());
  }

  @Test
  void refreshTokenCannotBeUsedAsAnAccessToken() throws Exception {
    String refreshToken = loginBody().get("refreshToken").asText();
    mvc.perform(get("/api/vehicles").header("Authorization", bearer(refreshToken)))
        .andExpect(status().isUnauthorized());
  }

  @Test
  void refreshMintsAWorkingAccessToken() throws Exception {
    String refreshToken = loginBody().get("refreshToken").asText();

    String body =
        mvc.perform(
                post("/api/auth/refresh")
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(objectMapper.writeValueAsString(Map.of("refreshToken", refreshToken))))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.accessToken").isNotEmpty())
            .andReturn()
            .getResponse()
            .getContentAsString();

    String newAccess = objectMapper.readTree(body).get("accessToken").asText();
    mvc.perform(get("/api/vehicles").header("Authorization", bearer(newAccess)))
        .andExpect(status().isOk());
  }

  @Test
  void accessTokenIsRejectedByRefresh() throws Exception {
    String access = accessToken(ADMIN_EMAIL, ADMIN_PASSWORD);
    mvc.perform(
            post("/api/auth/refresh")
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.writeValueAsString(Map.of("refreshToken", access))))
        .andExpect(status().isUnauthorized())
        .andExpect(jsonPath("$.code").value("INVALID_TOKEN"));
  }

  @Test
  void malformedLoginBodyIs400WithFieldErrors() throws Exception {
    mvc.perform(
            post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\":\"not-an-email\",\"password\":\"short\"}"))
        .andExpect(status().isBadRequest())
        .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
        .andExpect(jsonPath("$.errors").isArray());
  }

  private com.fasterxml.jackson.databind.JsonNode loginBody() throws Exception {
    String body =
        mvc.perform(
                post("/api/auth/login")
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(
                        objectMapper.writeValueAsString(
                            Map.of("email", ADMIN_EMAIL, "password", ADMIN_PASSWORD))))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();
    return objectMapper.readTree(body);
  }

  private String expiredAccessToken(String email) {
    SecretKey key = Keys.hmacShaKeyFor(jwtProperties.secret().getBytes(StandardCharsets.UTF_8));
    Instant issued = Instant.now().minus(Duration.ofHours(2));
    String token =
        Jwts.builder()
            .issuer(jwtProperties.issuer())
            .subject(email)
            .claim("uid", UUID.randomUUID().toString())
            .claim("role", Role.ADMIN.name())
            .claim("typ", "access")
            .issuedAt(Date.from(issued))
            .expiration(Date.from(issued.plusSeconds(60)))
            .signWith(key, Jwts.SIG.HS256)
            .compact();
    assertThat(token).isNotBlank();
    return token;
  }
}
