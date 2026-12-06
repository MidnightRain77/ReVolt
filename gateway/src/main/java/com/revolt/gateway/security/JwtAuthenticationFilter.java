package com.revolt.gateway.security;

import com.revolt.gateway.user.UserRepository;
import io.jsonwebtoken.JwtException;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.springframework.http.HttpHeaders;
import org.springframework.lang.NonNull;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.authentication.WebAuthenticationDetailsSource;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Authenticates requests from the {@code Authorization: Bearer <access token>} header.
 *
 * <p>The role is re-read from the database on every request, so a revoked or re-roled user loses
 * access as soon as their next call arrives, without waiting for the token to expire. An invalid or
 * expired token is never a 500: the filter leaves the request unauthenticated and the entry point
 * answers 401.
 */
public class JwtAuthenticationFilter extends OncePerRequestFilter {

  private static final String BEARER_PREFIX = "Bearer ";

  private final JwtService jwtService;
  private final UserRepository users;

  public JwtAuthenticationFilter(JwtService jwtService, UserRepository users) {
    this.jwtService = jwtService;
    this.users = users;
  }

  @Override
  protected void doFilterInternal(
      @NonNull HttpServletRequest request,
      @NonNull HttpServletResponse response,
      @NonNull FilterChain filterChain)
      throws ServletException, IOException {

    String header = request.getHeader(HttpHeaders.AUTHORIZATION);
    if (header != null && header.regionMatches(true, 0, BEARER_PREFIX, 0, BEARER_PREFIX.length())) {
      String token = header.substring(BEARER_PREFIX.length()).trim();
      try {
        JwtService.TokenClaims claims = jwtService.parseAccessToken(token);
        if (SecurityContextHolder.getContext().getAuthentication() == null) {
          users
              .findByEmail(claims.email())
              .ifPresent(
                  user -> {
                    var authorities =
                        java.util.List.of(new SimpleGrantedAuthority(user.getRole().authority()));
                    var authentication =
                        new UsernamePasswordAuthenticationToken(user.getEmail(), null, authorities);
                    authentication.setDetails(
                        new WebAuthenticationDetailsSource().buildDetails(request));
                    SecurityContextHolder.getContext().setAuthentication(authentication);
                  });
        }
      } catch (JwtException | IllegalArgumentException ex) {
        SecurityContextHolder.clearContext();
        logger.debug("Rejected bearer token: " + ex.getMessage());
      }
    }

    filterChain.doFilter(request, response);
  }
}
