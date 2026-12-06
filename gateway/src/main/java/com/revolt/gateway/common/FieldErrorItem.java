package com.revolt.gateway.common;

/**
 * One validation failure, shaped for {@code problem+json} (RFC 7807).
 *
 * @param row the 1-based CSV data row when the error came from a file upload, otherwise {@code
 *     null}
 * @param field the request field or CSV column
 * @param message a human-readable reason
 */
public record FieldErrorItem(Integer row, String field, String message) {}
