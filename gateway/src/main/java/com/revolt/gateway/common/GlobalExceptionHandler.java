package com.revolt.gateway.common;

import jakarta.validation.ConstraintViolationException;
import java.time.Instant;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.lang.NonNull;
import org.springframework.lang.Nullable;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/**
 * Turns every failure into RFC 7807 {@code application/problem+json} (CLAUDE.md §13).
 *
 * <p>Body shape: {@code type, title, status, detail, instance, timestamp, code, errors[]}. Internal
 * details and stack traces are never exposed; an unexpected exception is logged once and answered
 * with a generic 500.
 */
@RestControllerAdvice
public class GlobalExceptionHandler extends ResponseEntityExceptionHandler {

  private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

  @ExceptionHandler(ApiException.class)
  public ResponseEntity<ProblemDetail> handleApiException(ApiException ex) {
    ProblemDetail problem =
        problem(
            ex.status(), ex.code(), ex.getMessage(), ex.errors().toArray(FieldErrorItem[]::new));
    return respond(ex.status(), problem);
  }

  @ExceptionHandler(BadCredentialsException.class)
  public ResponseEntity<ProblemDetail> handleBadCredentials(BadCredentialsException ex) {
    ProblemDetail problem =
        problem(
            HttpStatus.UNAUTHORIZED,
            "INVALID_CREDENTIALS",
            "Email or password is incorrect",
            new FieldErrorItem[0]);
    return respond(HttpStatus.UNAUTHORIZED, problem);
  }

  @ExceptionHandler(AccessDeniedException.class)
  public ResponseEntity<ProblemDetail> handleAccessDenied(AccessDeniedException ex) {
    ProblemDetail problem =
        problem(
            HttpStatus.FORBIDDEN,
            "FORBIDDEN",
            "Your role does not grant access to this resource",
            new FieldErrorItem[0]);
    return respond(HttpStatus.FORBIDDEN, problem);
  }

  @ExceptionHandler(io.jsonwebtoken.JwtException.class)
  public ResponseEntity<ProblemDetail> handleJwt(io.jsonwebtoken.JwtException ex) {
    ProblemDetail problem =
        problem(
            HttpStatus.UNAUTHORIZED,
            "INVALID_TOKEN",
            "Token is invalid or expired",
            new FieldErrorItem[0]);
    return respond(HttpStatus.UNAUTHORIZED, problem);
  }

  @ExceptionHandler(ConstraintViolationException.class)
  public ResponseEntity<ProblemDetail> handleConstraintViolation(ConstraintViolationException ex) {
    List<FieldErrorItem> errors =
        ex.getConstraintViolations().stream()
            .map(
                violation ->
                    new FieldErrorItem(
                        null, violation.getPropertyPath().toString(), violation.getMessage()))
            .toList();
    ProblemDetail problem =
        problem(
            HttpStatus.BAD_REQUEST,
            "VALIDATION_FAILED",
            "Request validation failed",
            errors.toArray(FieldErrorItem[]::new));
    return respond(HttpStatus.BAD_REQUEST, problem);
  }

  @Override
  protected ResponseEntity<Object> handleMaxUploadSizeExceededException(
      @NonNull MaxUploadSizeExceededException ex,
      @NonNull HttpHeaders headers,
      @NonNull HttpStatusCode status,
      @NonNull WebRequest request) {
    ProblemDetail problem =
        problem(
            HttpStatus.PAYLOAD_TOO_LARGE,
            "PAYLOAD_TOO_LARGE",
            "Uploaded file exceeds the 2 MB limit",
            new FieldErrorItem[0]);
    return respond(HttpStatus.PAYLOAD_TOO_LARGE, problem, Object.class);
  }

  @Override
  protected ResponseEntity<Object> handleMethodArgumentNotValid(
      @NonNull MethodArgumentNotValidException ex,
      @NonNull HttpHeaders headers,
      @NonNull HttpStatusCode status,
      @NonNull WebRequest request) {
    List<FieldErrorItem> errors =
        ex.getBindingResult().getAllErrors().stream()
            .map(
                error ->
                    error instanceof FieldError fieldError
                        ? new FieldErrorItem(
                            null, fieldError.getField(), fieldError.getDefaultMessage())
                        : new FieldErrorItem(null, null, error.getDefaultMessage()))
            .toList();
    ProblemDetail problem =
        problem(
            HttpStatus.BAD_REQUEST,
            "VALIDATION_FAILED",
            "Request validation failed",
            errors.toArray(FieldErrorItem[]::new));
    return respond(HttpStatus.BAD_REQUEST, problem, Object.class);
  }

  @Override
  protected ResponseEntity<Object> handleExceptionInternal(
      @NonNull Exception ex,
      @Nullable Object body,
      @NonNull HttpHeaders headers,
      @NonNull HttpStatusCode statusCode,
      @NonNull WebRequest request) {
    if (statusCode.is5xxServerError()) {
      log.error("Request failed with status {}", statusCode.value(), ex);
    }
    if (body instanceof ProblemDetail detail) {
      return respond(statusOf(statusCode), detail, Object.class);
    }
    ProblemDetail problem =
        problem(
            statusOf(statusCode),
            statusOf(statusCode).name(),
            "The request could not be processed",
            new FieldErrorItem[0]);
    return respond(statusOf(statusCode), problem, Object.class);
  }

  private static HttpStatus statusOf(HttpStatusCode statusCode) {
    return HttpStatus.valueOf(statusCode.value());
  }

  private static ProblemDetail problem(
      HttpStatus status, String code, String detail, FieldErrorItem[] errors) {
    ProblemDetail problem = ProblemDetail.forStatusAndDetail(status, detail);
    problem.setTitle(status.getReasonPhrase());
    problem.setProperty("code", code);
    problem.setProperty("timestamp", Instant.now());
    if (errors.length > 0) {
      problem.setProperty("errors", errors);
    }
    return problem;
  }

  private static ResponseEntity<ProblemDetail> respond(HttpStatus status, ProblemDetail problem) {
    return ResponseEntity.status(status)
        .contentType(MediaType.APPLICATION_PROBLEM_JSON)
        .body(problem);
  }

  /** Keeps the base class's override signature while still answering with problem+json. */
  private static <T> ResponseEntity<T> respond(
      HttpStatus status, ProblemDetail problem, Class<T> ignored) {
    return ResponseEntity.status(status)
        .contentType(MediaType.APPLICATION_PROBLEM_JSON)
        .header(HttpHeaders.CACHE_CONTROL, "no-store")
        .body(ignored.cast(problem));
  }
}
