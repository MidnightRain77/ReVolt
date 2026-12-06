package com.revolt.gateway.common;

import org.springframework.http.HttpStatus;

/** 409 — the request conflicts with existing state (e.g. a duplicate VIN). */
public class ConflictException extends ApiException {

  public ConflictException(String message) {
    super(HttpStatus.CONFLICT, "CONFLICT", message);
  }
}
