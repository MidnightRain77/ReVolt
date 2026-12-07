package com.revolt.gateway.security;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.common.ClientAddress;
import com.revolt.gateway.config.RateLimitProperties;
import io.github.bucket4j.Bandwidth;
import io.github.bucket4j.Bucket;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Duration;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ProblemDetail;
import org.springframework.lang.NonNull;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Per-client token-bucket rate limiting for the two unauthenticated surfaces (CLAUDE.md §13):
 * {@code POST /api/auth/login} (brute-force protection) and {@code /api/public/**} (customer links,
 * certificate verification).
 *
 * <p>Buckets are held in memory, keyed by client address and surface. That is deliberate for a
 * single-instance prototype; with several gateway replicas the buckets move to Redis (the Redis
 * dependency is already in the stack) so the limit is cluster-wide.
 */
public class RateLimitFilter extends OncePerRequestFilter {

  private static final String LOGIN_PATH = "/api/auth/login";
  private static final String PUBLIC_PREFIX = "/api/public/";
  private static final String COPILOT_PATH = "/api/copilot/chat";
  private static final String AGENT_PREFIX = "/api/agent/";

  private final Map<String, Bucket> buckets = new ConcurrentHashMap<>();
  private final RateLimitProperties properties;
  private final ObjectMapper objectMapper;

  public RateLimitFilter(RateLimitProperties properties, ObjectMapper objectMapper) {
    this.properties = properties;
    this.objectMapper = objectMapper;
  }

  @Override
  protected void doFilterInternal(
      @NonNull HttpServletRequest request,
      @NonNull HttpServletResponse response,
      @NonNull FilterChain filterChain)
      throws ServletException, IOException {

    String path = request.getRequestURI();
    String key = bucketKey(request, path);

    if (key == null || buckets.computeIfAbsent(key, ignored -> newBucket(key)).tryConsume(1)) {
      filterChain.doFilter(request, response);
      return;
    }

    writeTooManyRequests(response, path);
  }

  private String bucketKey(HttpServletRequest request, String path) {
    if (path.equals(LOGIN_PATH) && "POST".equalsIgnoreCase(request.getMethod())) {
      return "login:" + ClientAddress.of(request);
    }
    if (path.startsWith(PUBLIC_PREFIX)) {
      return "public:" + ClientAddress.of(request);
    }
    if (path.equals(COPILOT_PATH) && "POST".equalsIgnoreCase(request.getMethod())) {
      // A chat turn costs an LLM call, so it gets its own tighter bucket.
      return "copilot:" + ClientAddress.of(request);
    }
    if (path.startsWith(AGENT_PREFIX)) {
      // One orchestrator turn can call several tools; the bucket is per client, not per tool.
      return "agent:" + ClientAddress.of(request);
    }
    return null;
  }

  private Bucket newBucket(String key) {
    int capacity =
        key.startsWith("login:")
            ? properties.loginCapacity()
            : key.startsWith("copilot:")
                ? properties.copilotCapacity()
                : key.startsWith("agent:")
                    ? properties.agentCapacity()
                    : properties.publicCapacity();
    Duration window = properties.window();
    return Bucket.builder()
        .addLimit(Bandwidth.builder().capacity(capacity).refillGreedy(capacity, window).build())
        .build();
  }

  private void writeTooManyRequests(HttpServletResponse response, String path) throws IOException {
    long retryAfterSeconds = Math.max(1, properties.window().toSeconds());
    ProblemDetail problem = ProblemDetail.forStatus(HttpStatus.TOO_MANY_REQUESTS);
    problem.setTitle(HttpStatus.TOO_MANY_REQUESTS.getReasonPhrase());
    problem.setDetail("Too many requests — retry in " + retryAfterSeconds + "s.");
    problem.setProperty("code", "RATE_LIMITED");
    problem.setProperty("retryAfterSeconds", retryAfterSeconds);
    problem.setProperty("path", path);

    response.setStatus(HttpStatus.TOO_MANY_REQUESTS.value());
    response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
    response.setCharacterEncoding("UTF-8");
    response.setHeader(HttpHeaders.RETRY_AFTER, Long.toString(retryAfterSeconds));
    objectMapper.writeValue(response.getOutputStream(), problem);
  }
}
