package com.revolt.gateway.seed;

import com.revolt.gateway.config.SeedDataProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.stereotype.Component;

/**
 * Seeds the synthetic fleet at startup when {@code SEED_ON_BOOT=true} (the compose stack does), or
 * for a one-off {@code make seed} run.
 *
 * <p>With {@code SEED_DATA_EXIT_AFTER=true} the JVM stops once seeding finishes, which is what
 * turns the same application into the seeding CLI: {@code docker compose run --rm gateway}.
 */
@Component
@ConditionalOnProperty(name = "revolt.seed-data.enabled", havingValue = "true")
public class SeedRunner implements ApplicationRunner {

  private static final Logger log = LoggerFactory.getLogger(SeedRunner.class);

  private final SeedService seedService;
  private final SeedDataProperties properties;
  private final ConfigurableApplicationContext context;

  public SeedRunner(
      SeedService seedService,
      SeedDataProperties properties,
      ConfigurableApplicationContext context) {
    this.seedService = seedService;
    this.properties = properties;
    this.context = context;
  }

  @Override
  public void run(ApplicationArguments args) {
    log.info("Seeding synthetic fleet from {}", properties.file());
    try {
      seedService.seed();
    } catch (RuntimeException ex) {
      // A failed import must not stop the gateway: the demo can still register a car by hand.
      log.error("Fleet seeding failed", ex);
    }
    if (properties.exitAfterSeed()) {
      log.info("Seeding finished; exiting because SEED_DATA_EXIT_AFTER=true");
      SpringApplication.exit(context, () -> 0);
    }
  }
}
