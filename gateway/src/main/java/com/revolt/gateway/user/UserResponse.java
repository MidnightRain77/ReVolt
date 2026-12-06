package com.revolt.gateway.user;

import java.time.Instant;
import java.util.UUID;

/** An operator account, without its password hash. */
public record UserResponse(UUID id, String email, Role role, Instant createdAt) {

  static UserResponse from(User user) {
    return new UserResponse(user.getId(), user.getEmail(), user.getRole(), user.getCreatedAt());
  }
}
