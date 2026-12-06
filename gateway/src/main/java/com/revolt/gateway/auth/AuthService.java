package com.revolt.gateway.auth;

import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.security.JwtService;
import com.revolt.gateway.user.User;
import com.revolt.gateway.user.UserRepository;
import io.jsonwebtoken.JwtException;
import java.util.Locale;
import java.util.Map;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

/**
 * Authentication (CLAUDE.md §13).
 *
 * <p>Passwords are verified against BCrypt hashes; a wrong password and an unknown email produce
 * the same 401, so the endpoint cannot be used to enumerate accounts. Every attempt — success or
 * failure — is audited with the client address.
 */
@Service
public class AuthService {

  private final UserRepository users;
  private final PasswordEncoder passwordEncoder;
  private final JwtService jwtService;
  private final AuditService auditService;

  public AuthService(
      UserRepository users,
      PasswordEncoder passwordEncoder,
      JwtService jwtService,
      AuditService auditService) {
    this.users = users;
    this.passwordEncoder = passwordEncoder;
    this.jwtService = jwtService;
    this.auditService = auditService;
  }

  public TokenResponse login(LoginRequest request, String clientAddress) {
    String email = normalizeEmail(request.email());
    var found = users.findByEmail(email);

    if (found.isEmpty()
        || !passwordEncoder.matches(request.password(), found.get().getPasswordHash())) {
      auditService.record(
          email,
          AuditAction.LOGIN_FAILED,
          "USER",
          found.map(user -> user.getId().toString()).orElse(null),
          Map.of("ip", clientAddress));
      throw new BadCredentialsException("Email or password is incorrect");
    }

    User user = found.get();
    auditService.record(
        user.getEmail(),
        AuditAction.LOGIN,
        "USER",
        user.getId().toString(),
        Map.of("ip", clientAddress));
    return issue(user);
  }

  public TokenResponse refresh(String refreshToken) {
    JwtService.TokenClaims claims;
    try {
      claims = jwtService.parseRefreshToken(refreshToken);
    } catch (JwtException | IllegalArgumentException ex) {
      throw new JwtException("Refresh token is invalid or expired", ex);
    }
    User user =
        users
            .findByEmail(claims.email())
            .orElseThrow(() -> new JwtException("Refresh token refers to an unknown user"));
    return issue(user);
  }

  private TokenResponse issue(User user) {
    JwtService.IssuedTokens tokens = jwtService.issue(user);
    return new TokenResponse(
        tokens.accessToken(),
        tokens.refreshToken(),
        "Bearer",
        tokens.expiresInSeconds(),
        new UserSummary(user.getId(), user.getEmail(), user.getRole().name()));
  }

  static String normalizeEmail(String email) {
    return email == null ? null : email.trim().toLowerCase(Locale.ROOT);
  }
}
