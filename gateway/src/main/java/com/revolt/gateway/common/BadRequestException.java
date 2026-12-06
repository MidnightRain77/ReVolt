package com.revolt.gateway.common;

import java.util.List;
import org.springframework.http.HttpStatus;

/** 400 — the request is syntactically fine but semantically invalid. */
public class BadRequestException extends ApiException {

  public BadRequestException(String message) {
    super(HttpStatus.BAD_REQUEST, "BAD_REQUEST", message);
  }

  public BadRequestException(String message, List<FieldErrorItem> errors) {
    super(HttpStatus.BAD_REQUEST, "VALIDATION_FAILED", message, errors);
  }
}
