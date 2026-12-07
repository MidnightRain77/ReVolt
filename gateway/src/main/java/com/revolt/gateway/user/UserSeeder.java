package com.revolt.gateway.user;

import com.revolt.gateway.config.SeedProperties;
import java.util.Locale;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * Creates the three operator accounts on first start (CLAUDE.md §6 {@code user}).
 *
 * <p>Credentials come from {@code SEED_*_EMAIL}/{@code SEED_*_PASSWORD} in the environment. Blank
 * values skip that role, and an existing email is never overwritten, so a restart cannot reset a
 * password. Passwords are never logged.
 */
@Component
public class UserSeeder implements ApplicationRunner {

  private static final Logger log = LoggerFactory.getLogger(UserSeeder.class);
  private static final int MIN_PASSWORD_LENGTH = 8;

  private final UserRepository users;
  private final PasswordEncoder passwordEncoder;
  private final SeedProperties properties;

  public UserSeeder(
      UserRepository users, PasswordEncoder passwordEncoder, SeedProperties properties) {
    this.users = users;
    this.passwordEncoder = passwordEncoder;
    this.properties = properties;
  }

  @Override
  @Transactional
  public void run(ApplicationArguments args) {
    seed(properties.adminEmail(), properties.adminPassword(), Role.ADMIN);
    seed(properties.managerEmail(), properties.managerPassword(), Role.MANAGER);
    seed(properties.appraiserEmail(), properties.appraiserPassword(), Role.APPRAISER);
    seed(properties.agentEmail(), properties.agentPassword(), Role.AGENT);
  }

  private void seed(String email, String password, Role role) {
    if (email == null || email.isBlank() || password == null || password.isBlank()) {
      log.warn("Skipping {} seed user: email and password must both be set", role);
      return;
    }
    String normalized = email.trim().toLowerCase(Locale.ROOT);
    if (users.existsByEmail(normalized)) {
      return;
    }
    if (password.length() < MIN_PASSWORD_LENGTH) {
      throw new IllegalStateException(
          "Seed password for " + normalized + " must be at least 8 characters");
    }

    User user = new User();
    user.setEmail(normalized);
    user.setPasswordHash(passwordEncoder.encode(password));
    user.setRole(role);
    users.save(user);
    log.info("Seeded {} user {}", role, normalized);
  }
}
