package com.revolt.gateway.common;

import org.springframework.http.HttpStatus;

/** 404 — the addressed entity does not exist (or is not visible to the caller). */
public class NotFoundException extends ApiException {

  public NotFoundException(String message) {
    super(HttpStatus.NOT_FOUND, "NOT_FOUND", message);
  }
}
