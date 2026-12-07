package com.revolt.gateway.security;

import com.revolt.gateway.config.JwtProperties;
import com.revolt.gateway.user.Role;
import com.revolt.gateway.user.User;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.Date;
import java.util.UUID;
import javax.crypto.SecretKey;
import org.springframework.stereotype.Service;

/**
 * Issues and verifies HS256 JSON Web Tokens (CLAUDE.md §13).
 *
 * <p>Access tokens (15 min) authorise requests; refresh tokens (7 days) only mint new pairs. Both
 * carry {@code typ}, so a refresh token can never be replayed as an access token. The signing key
 * comes from {@code JWT_SECRET}; a secret shorter than 32 bytes aborts startup rather than
 * degrading to a weak key.
 */
@Service
public class JwtService {

  public static final String ACCESS_TOKEN = "access";
  public static final String REFRESH_TOKEN = "refresh";
  private static final String TYPE_CLAIM = "typ";
  private static final String USER_ID_CLAIM = "uid";
  private static final String ROLE_CLAIM = "role";
  private static final String SCOPE_CLAIM = "scope";

  /** Scope carried by a service-account token; agent endpoints require the AGENT role too. */
  public static final String AGENT_SCOPE = "agent";

  private static final int MIN_SECRET_BYTES = 32;

  private final SecretKey key;
  private final String issuer;
  private final Duration accessTtl;
  private final Duration refreshTtl;

  public JwtService(JwtProperties properties) {
    byte[] secret =
        properties.secret() == null
            ? new byte[0]
            : properties.secret().getBytes(StandardCharsets.UTF_8);
    if (secret.length < MIN_SECRET_BYTES) {
      throw new IllegalStateException(
          "JWT_SECRET must be at least "
              + MIN_SECRET_BYTES
              + " bytes (got "
              + secret.length
              + "). Set it in the environment — refusing to start with a weak key.");
    }
    this.key = Keys.hmacShaKeyFor(secret);
    this.issuer = properties.issuer();
    this.accessTtl = properties.accessTtl();
    this.refreshTtl = properties.refreshTtl();
  }

  /** Mints a fresh access/refresh pair for {@code user}. */
  public IssuedTokens issue(User user) {
    Instant now = Instant.now();
    String access = build(user, ACCESS_TOKEN, accessTtl, now);
    String refresh = build(user, REFRESH_TOKEN, refreshTtl, now);
    return new IssuedTokens(access, refresh, accessTtl.toSeconds());
  }

  /**
   * Verifies an access token.
   *
   * @throws JwtException when the signature, issuer, expiry or token type is wrong
   */
  public TokenClaims parseAccessToken(String token) {
    return parse(token, ACCESS_TOKEN);
  }

  /**
   * Verifies a refresh token.
   *
   * @throws JwtException when the signature, issuer, expiry or token type is wrong
   */
  public TokenClaims parseRefreshToken(String token) {
    return parse(token, REFRESH_TOKEN);
  }

  private String build(User user, String type, Duration ttl, Instant now) {
    return Jwts.builder()
        .issuer(issuer)
        .subject(user.getEmail())
        .claim(USER_ID_CLAIM, user.getId().toString())
        .claim(ROLE_CLAIM, user.getRole().name())
        .claim(SCOPE_CLAIM, user.getRole() == Role.AGENT ? AGENT_SCOPE : "user")
        .claim(TYPE_CLAIM, type)
        .id(UUID.randomUUID().toString())
        .issuedAt(Date.from(now))
        .expiration(Date.from(now.plus(ttl)))
        .signWith(key, Jwts.SIG.HS256)
        .compact();
  }

  private TokenClaims parse(String token, String expectedType) {
    Claims claims =
        Jwts.parser()
            .verifyWith(key)
            .requireIssuer(issuer)
            .build()
            .parseSignedClaims(token)
            .getPayload();
    String type = claims.get(TYPE_CLAIM, String.class);
    if (!expectedType.equals(type)) {
      throw new JwtException("Expected a " + expectedType + " token");
    }
    return new TokenClaims(
        UUID.fromString(claims.get(USER_ID_CLAIM, String.class)),
        claims.getSubject(),
        Role.valueOf(claims.get(ROLE_CLAIM, String.class)),
        claims.get(SCOPE_CLAIM, String.class));
  }

  /** The signed identity carried by a verified token. */
  public record TokenClaims(UUID userId, String email, Role role, String scope) {}

  /** A freshly minted token pair; {@code expiresInSeconds} describes the access token. */
  public record IssuedTokens(String accessToken, String refreshToken, long expiresInSeconds) {}
}
