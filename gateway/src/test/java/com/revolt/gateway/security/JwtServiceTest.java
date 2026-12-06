package com.revolt.gateway.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.revolt.gateway.config.JwtProperties;
import com.revolt.gateway.user.Role;
import com.revolt.gateway.user.User;
import io.jsonwebtoken.JwtException;
import java.time.Duration;
import java.util.UUID;
import org.junit.jupiter.api.Test;

/** JWT rules from CLAUDE.md §13, without a Spring context or a database. */
class JwtServiceTest {

  private static final String SECRET = "0123456789abcdef0123456789abcdef";
  private static final String OTHER_SECRET = "fedcba9876543210fedcba9876543210";

  private final JwtService jwtService =
      new JwtService(
          new JwtProperties(SECRET, "revolt-gateway", Duration.ofMinutes(15), Duration.ofDays(7)));

  @Test
  void refusesToStartWithASecretShorterThanThirtyTwoBytes() {
    assertThatThrownBy(
            () ->
                new JwtService(
                    new JwtProperties(
                        "too-short", "revolt-gateway", Duration.ofMinutes(15), Duration.ofDays(7))))
        .isInstanceOf(IllegalStateException.class)
        .hasMessageContaining("JWT_SECRET");
  }

  @Test
  void refusesToStartWithAnEmptySecret() {
    assertThatThrownBy(
            () ->
                new JwtService(
                    new JwtProperties(
                        "", "revolt-gateway", Duration.ofMinutes(15), Duration.ofDays(7))))
        .isInstanceOf(IllegalStateException.class);
  }

  @Test
  void issuesAnAccessTokenThatCarriesTheUserAndExpiresInFifteenMinutes() {
    JwtService.IssuedTokens tokens = jwtService.issue(appraiser());

    assertThat(tokens.expiresInSeconds()).isEqualTo(900);
    JwtService.TokenClaims claims = jwtService.parseAccessToken(tokens.accessToken());
    assertThat(claims.email()).isEqualTo("appraiser@revolt.local");
    assertThat(claims.role()).isEqualTo(Role.APPRAISER);
  }

  @Test
  void refreshTokenIsNotAnAccessToken() {
    JwtService.IssuedTokens tokens = jwtService.issue(appraiser());
    assertThatThrownBy(() -> jwtService.parseAccessToken(tokens.refreshToken()))
        .isInstanceOf(JwtException.class);
    assertThatThrownBy(() -> jwtService.parseRefreshToken(tokens.accessToken()))
        .isInstanceOf(JwtException.class);
  }

  @Test
  void tokensSignedWithAnotherSecretAreRejected() {
    String token = jwtService.issue(appraiser()).accessToken();
    JwtService other =
        new JwtService(
            new JwtProperties(
                OTHER_SECRET, "revolt-gateway", Duration.ofMinutes(15), Duration.ofDays(7)));

    assertThatThrownBy(() -> other.parseAccessToken(token)).isInstanceOf(JwtException.class);
  }

  private static User appraiser() {
    User user = new User();
    user.setId(UUID.randomUUID());
    user.setEmail("appraiser@revolt.local");
    user.setPasswordHash("$2a$11$not-a-real-hash");
    user.setRole(Role.APPRAISER);
    return user;
  }
}
