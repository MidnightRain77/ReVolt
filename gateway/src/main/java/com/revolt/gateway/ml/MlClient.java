package com.revolt.gateway.ml;

import com.revolt.gateway.common.ApiException;
import com.revolt.gateway.config.MlProperties;
import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.reactor.circuitbreaker.operator.CircuitBreakerOperator;
import io.netty.channel.ChannelOption;
import java.io.IOException;
import java.time.Duration;
import java.util.concurrent.TimeoutException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.client.reactive.ReactorClientHttpConnector;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientRequestException;
import org.springframework.web.reactive.function.client.WebClientResponseException;
import reactor.core.publisher.Mono;
import reactor.netty.http.client.HttpClient;
import reactor.util.retry.Retry;

/**
 * The only way the gateway talks to the ml-service (CLAUDE.md §4: stateless compute).
 *
 * <p>Every call is bounded: a per-attempt timeout of {@code revolt.ml.timeout} (2 s), one retry on
 * transport failures and 5xx responses, and a circuit breaker that fails fast while the service is
 * down instead of stacking two-second waits on a dealer's screen. A failed call is always a
 * problem+json response: 503 {@code ML_UNAVAILABLE} when the service is unreachable, times out or
 * the breaker is open, and 502 {@code ML_REJECTED} when it answered with an error of its own.
 */
@Service
public class MlClient {

  private static final Logger log = LoggerFactory.getLogger(MlClient.class);

  private final WebClient client;
  private final CircuitBreaker circuitBreaker;
  private final Duration timeout;
  private final int retries;

  public MlClient(
      MlProperties properties, com.fasterxml.jackson.databind.ObjectMapper objectMapper) {
    this.timeout = properties.timeout();
    this.retries = Math.max(0, properties.retries());
    this.circuitBreaker =
        CircuitBreaker.of(
            "ml-service",
            CircuitBreakerConfig.custom()
                .failureRateThreshold(50f)
                .slidingWindowSize(10)
                .minimumNumberOfCalls(5)
                .waitDurationInOpenState(Duration.ofSeconds(10))
                .permittedNumberOfCallsInHalfOpenState(2)
                .recordException(MlClient::isBreakerFailure)
                .build());

    HttpClient httpClient =
        HttpClient.create()
            .option(
                ChannelOption.CONNECT_TIMEOUT_MILLIS,
                (int) Math.min(1000, Math.max(1, timeout.toMillis())))
            .responseTimeout(timeout);

    // The application's ObjectMapper (JavaTimeModule, ISO-8601 dates) must drive the wire format:
    // WebClient's own default encoder writes LocalDate as [2026,12,8], which the ml-service's
    // Pydantic `date` fields reject with a 422.
    var encoder =
        new org.springframework.http.codec.json.Jackson2JsonEncoder(
            objectMapper, MediaType.APPLICATION_JSON);
    var decoder =
        new org.springframework.http.codec.json.Jackson2JsonDecoder(
            objectMapper, MediaType.APPLICATION_JSON);

    this.client =
        WebClient.builder()
            .baseUrl(properties.baseUrl())
            .clientConnector(new ReactorClientHttpConnector(httpClient))
            .codecs(
                codecs -> {
                  codecs.defaultCodecs().maxInMemorySize(4 * 1024 * 1024);
                  codecs.defaultCodecs().jackson2JsonEncoder(encoder);
                  codecs.defaultCodecs().jackson2JsonDecoder(decoder);
                })
            .build()
            .mutate()
            .defaultHeader("Accept", MediaType.APPLICATION_JSON_VALUE)
            .build();
  }

  /** {@code POST /v1/appraise}: the full §7 pipeline for one vehicle. */
  public MlDtos.AppraisalResponse appraise(MlDtos.AppraisalRequest request) {
    return post("/v1/appraise", request, MlDtos.AppraisalResponse.class);
  }

  /** {@code POST /v1/mock/vauto/book-value}: the MOCK vAuto valuation. */
  public MlDtos.BookValueResponse bookValue(MlDtos.BookValueRequest request) {
    return post("/v1/mock/vauto/book-value", request, MlDtos.BookValueResponse.class);
  }

  /** {@code POST /v1/sim/next-obd}: the simulator's next plausible OBD reading (§7.6). */
  public MlDtos.SimNextObdResponse nextObd(MlDtos.SimNextObdRequest request) {
    return post("/v1/sim/next-obd", request, MlDtos.SimNextObdResponse.class);
  }

  /** {@code GET /v1/reference/cohort}: the cohort SoH_ref table, cached by the caller. */
  public MlDtos.CohortResponse cohort() {
    return get("/v1/reference/cohort", MlDtos.CohortResponse.class);
  }

  private <T> T get(String path, Class<T> type) {
    Mono<T> call =
        client
            .get()
            .uri(path)
            .retrieve()
            .onStatus(
                HttpStatusCode::isError,
                response ->
                    response
                        .bodyToMono(String.class)
                        .defaultIfEmpty("")
                        .flatMap(
                            text ->
                                Mono.error(new MlRejectedException(response.statusCode(), text))))
            .bodyToMono(type)
            .timeout(timeout)
            .retryWhen(
                Retry.max(retries)
                    .filter(MlClient::isRetryable)
                    .onRetryExhaustedThrow((spec, signal) -> signal.failure()))
            .transformDeferred(CircuitBreakerOperator.of(circuitBreaker));

    try {
      T response = call.block();
      if (response == null) {
        throw unavailable("ml-service returned an empty response", null);
      }
      return response;
    } catch (MlRejectedException ex) {
      log.warn("ml-service rejected GET {} with {}", path, ex.status);
      throw new ApiException(
          HttpStatus.BAD_GATEWAY,
          "ML_REJECTED",
          "The compute service could not serve the reference table");
    } catch (CallNotPermittedException ex) {
      throw unavailable(
          "The compute service is unavailable (circuit open); retry in a few seconds", ex);
    } catch (ApiException ex) {
      throw ex;
    } catch (RuntimeException ex) {
      throw unavailable("The compute service is unavailable; retry in a few seconds", ex);
    }
  }

  /**
   * {@code POST /v1/explain}: an explanation of an already-stored appraisal.
   *
   * <p>Slower than compute on purpose (a model call), so it gets its own 20 s budget while keeping
   * the same retry and circuit-breaker policy; the numeric guardrail runs inside the ml-service.
   */
  public MlDtos.ExplainResponse explain(
      com.fasterxml.jackson.databind.JsonNode appraisal, String audience) {
    return post(
        "/v1/explain",
        new MlDtos.ExplainRequest(appraisal, audience),
        MlDtos.ExplainResponse.class,
        Duration.ofSeconds(20));
  }

  /**
   * {@code POST /v1/copilot/chat}, decoded as Server-Sent Events so the gateway can forward the
   * event names the browser needs. Streams for up to a minute (a chat turn may use tools).
   */
  public reactor.core.publisher.Flux<org.springframework.http.codec.ServerSentEvent<String>>
      copilotStream(com.fasterxml.jackson.databind.JsonNode body) {
    return client
        .post()
        .uri("/v1/copilot/chat")
        .contentType(MediaType.APPLICATION_JSON)
        .accept(MediaType.TEXT_EVENT_STREAM)
        .bodyValue(body)
        .retrieve()
        .bodyToFlux(
            new org.springframework.core.ParameterizedTypeReference<
                org.springframework.http.codec.ServerSentEvent<String>>() {})
        .timeout(Duration.ofSeconds(60))
        .onErrorMap(MlClient::streamFailure);
  }

  private static ApiException streamFailure(Throwable failure) {
    if (failure instanceof ApiException api) {
      return api;
    }
    log.warn("ml-service copilot stream failed: {}", failure.toString());
    return new ApiException(
        HttpStatus.SERVICE_UNAVAILABLE,
        "ML_UNAVAILABLE",
        "The copilot is unavailable; retry in a few seconds");
  }

  private <T> T post(String path, Object body, Class<T> type) {
    return post(path, body, type, timeout);
  }

  private <T> T post(String path, Object body, Class<T> type, Duration callTimeout) {
    Mono<T> call =
        client
            .post()
            .uri(path)
            .contentType(MediaType.APPLICATION_JSON)
            .bodyValue(body)
            .retrieve()
            .onStatus(
                HttpStatusCode::isError,
                response ->
                    response
                        .bodyToMono(String.class)
                        .defaultIfEmpty("")
                        .flatMap(
                            text ->
                                Mono.error(new MlRejectedException(response.statusCode(), text))))
            .bodyToMono(type)
            .timeout(callTimeout)
            .retryWhen(
                Retry.max(retries)
                    .filter(MlClient::isRetryable)
                    .onRetryExhaustedThrow((spec, signal) -> signal.failure()))
            .transformDeferred(CircuitBreakerOperator.of(circuitBreaker));

    try {
      T response = call.block();
      if (response == null) {
        throw unavailable("ml-service returned an empty response", null);
      }
      return response;
    } catch (MlRejectedException ex) {
      log.warn("ml-service rejected {} with {}: {}", path, ex.status, ex.body);
      throw new ApiException(
          HttpStatus.BAD_GATEWAY,
          "ML_REJECTED",
          "The compute service could not process this appraisal; the request was not stored");
    } catch (CallNotPermittedException ex) {
      throw unavailable(
          "The compute service is unavailable (circuit open); retry in a few seconds", ex);
    } catch (ApiException ex) {
      throw ex;
    } catch (RuntimeException ex) {
      if (ex.getCause() instanceof MlRejectedException rejected) {
        log.warn("ml-service rejected {} with {}: {}", path, rejected.status, rejected.body);
        throw new ApiException(
            HttpStatus.BAD_GATEWAY,
            "ML_REJECTED",
            "The compute service could not process this appraisal; the request was not stored");
      }
      throw unavailable("The compute service is unavailable; retry in a few seconds", ex);
    }
  }

  private static ApiException unavailable(String message, Throwable cause) {
    if (cause != null) {
      log.warn("ml-service call failed: {}", cause.toString());
    }
    return new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "ML_UNAVAILABLE", message);
  }

  /** Retry transport failures and 5xx; a 4xx is our own bug and will not fix itself. */
  private static boolean isRetryable(Throwable failure) {
    if (failure instanceof MlRejectedException rejected) {
      return rejected.status.is5xxServerError();
    }
    return failure instanceof WebClientRequestException
        || failure instanceof TimeoutException
        || failure instanceof WebClientResponseException
        || failure instanceof IOException
        || (failure.getCause() != null && isRetryable(failure.getCause()));
  }

  private static boolean isBreakerFailure(Throwable failure) {
    if (failure instanceof MlRejectedException rejected) {
      return rejected.status.is5xxServerError();
    }
    return !(failure instanceof ApiException);
  }

  /** An error status returned by the ml-service, carrying its body for the log only. */
  static final class MlRejectedException extends RuntimeException {

    private final HttpStatusCode status;
    private final String body;

    MlRejectedException(HttpStatusCode status, String body) {
      super("ml-service returned " + status.value());
      this.status = status;
      this.body = body;
    }
  }
}
