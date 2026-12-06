package com.revolt.gateway.common;

import java.util.List;
import org.springframework.http.HttpStatus;

/**
 * A request that failed for a known, client-facing reason.
 *
 * <p>Carries the HTTP status, a stable machine-readable code and (optionally) per-field or per-row
 * errors, which {@link GlobalExceptionHandler} renders as RFC 7807 {@code problem+json}.
 */
public class ApiException extends RuntimeException {

  private final HttpStatus status;
  private final String code;
  private final List<FieldErrorItem> errors;

  public ApiException(HttpStatus status, String code, String message) {
    this(status, code, message, List.of());
  }

  public ApiException(HttpStatus status, String code, String message, List<FieldErrorItem> errors) {
    super(message);
    this.status = status;
    this.code = code;
    this.errors = errors == null ? List.of() : List.copyOf(errors);
  }

  public HttpStatus status() {
    return status;
  }

  public String code() {
    return code;
  }

  public List<FieldErrorItem> errors() {
    return errors;
  }
}
