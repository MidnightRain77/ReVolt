package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.support.MlStubs;
import com.revolt.gateway.support.TestVins;
import java.time.Duration;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.clients.consumer.ConsumerRecords;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.apache.kafka.common.serialization.StringDeserializer;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * The event loop against a real broker (CLAUDE.md §10): evidence in, one appraisal, one scored
 * event, the alerts topic, and duplicate delivery proven idempotent.
 */
@SpringBootTest(
    properties = {
      "revolt.events.enabled=true",
      "revolt.events.idempotency-store=memory",
      "spring.kafka.consumer.auto-offset-reset=earliest"
    })
class EventDrivenRescoringTest extends AbstractIntegrationTest {

  private static final KafkaContainer KAFKA =
      new KafkaContainer(DockerImageName.parse("apache/kafka-native:3.8.0"));

  static {
    KAFKA.start();
    Runtime.getRuntime().addShutdownHook(new Thread(KAFKA::stop));
  }

  @DynamicPropertySource
  static void kafkaProperties(DynamicPropertyRegistry registry) {
    registry.add("spring.kafka.bootstrap-servers", KAFKA::getBootstrapServers);
  }

  @Autowired private KafkaTemplate<String, String> kafka;
  @Autowired private ObjectMapper mapper;

  @Test
  void anEvidenceEventScoresOnceAndPublishesScoredAndAlertEvents() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF920101"), 2023);
    MlStubs.stubAppraisal(
        ML, MlStubs.appraisal(vin, "CPO", 94.2, 1.1, 20300.0, "WARRANTY_WINDOW"), 20000.0);
    String token = accessToken(MANAGER_EMAIL, MANAGER_PASSWORD);

    mvc.perform(
            post("/api/vehicles/" + vin + "/evidence")
                .header("Authorization", bearer(token))
                .contentType("application/json")
                .content(
                    """
                    {"type":"OBD_SNAPSHOT","sourceLabel":"test","payload":{"soce_pct":94.2}}
                    """))
        .andExpect(status().isCreated());

    await(
        "one appraisal after the consumer drains battery.evidence",
        () -> appraisals.findByVehicleVinOrderByCreatedAtDesc(vin).size() == 1,
        Duration.ofSeconds(30));

    JsonNode scored = consume("battery.scored", vin, Duration.ofSeconds(20));
    assertThat(scored).isNotNull();
    assertThat(scored.path("type").asText()).isEqualTo("VEHICLE_RESCORED");
    assertThat(scored.path("payload").path("soh_mean").asDouble()).isEqualTo(94.2);
    assertThat(scored.path("payload").path("route").asText()).isEqualTo("CPO");
    assertThat(scored.path("schema_version").asInt()).isEqualTo(1);

    JsonNode alert = consume("battery.alerts", vin, Duration.ofSeconds(20));
    assertThat(alert).isNotNull();
    assertThat(alert.path("payload").path("alert_type").asText()).isEqualTo("WARRANTY_WINDOW");
    assertThat(alert.path("payload").path("suggested_action").asText())
        .contains("battery inspection");
  }

  @Test
  void aRedeliveredEventIsProcessedOnlyOnce() throws Exception {
    String vin = createVehicle(TestVins.valid("5YJ3EA1S0PF920102"), 2022);
    MlStubs.stubAppraisal(ML, MlStubs.appraisal(vin, "RETAIL", 90.0, 1.4, 19000.0), 20000.0);

    String json = externalEvidenceEvent(vin).toString();
    kafka.send("battery.evidence", vin, json).get();
    await(
        "the first delivery is scored",
        () -> appraisals.findByVehicleVinOrderByCreatedAtDesc(vin).size() == 1,
        Duration.ofSeconds(30));
    assertThat(evidence.findByVehicleVinOrderByCapturedAtDesc(vin)).hasSize(1);

    // The identical envelope again (same event_id) must not store or score anything twice.
    kafka.send("battery.evidence", vin, json).get();
    Thread.sleep(3_000);
    assertThat(appraisals.findByVehicleVinOrderByCreatedAtDesc(vin)).hasSize(1);
    assertThat(evidence.findByVehicleVinOrderByCapturedAtDesc(vin)).hasSize(1);
  }

  private ObjectNode externalEvidenceEvent(String vin) {
    UUID eventId = UUID.randomUUID();
    ObjectNode envelope = mapper.createObjectNode();
    envelope.put("event_id", eventId.toString());
    envelope.put("type", "EVIDENCE_ADDED");
    envelope.put("vin", vin);
    envelope.put("occurred_at", Instant.now().toString());
    envelope.put("source", "test-producer");
    envelope.put("schema_version", 1);
    ObjectNode payload = envelope.putObject("payload");
    payload.put("correlation_id", eventId.toString());
    payload.put("evidence_type", "OBD_SNAPSHOT");
    payload.put("tier", "A");
    payload.put("captured_at", Instant.now().toString());
    payload.putObject("payload").put("soce_pct", 90.0).put("pack_temp_c", 25.0);
    return envelope;
  }

  /** Polls one topic (keyed by VIN) until a record arrives or the timeout elapses. */
  private JsonNode consume(String topic, String vin, Duration timeout) throws Exception {
    Map<String, Object> props = new HashMap<>();
    props.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, KAFKA.getBootstrapServers());
    props.put(ConsumerConfig.GROUP_ID_CONFIG, "test-reader-" + UUID.randomUUID());
    props.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
    props.put(ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
    props.put(ConsumerConfig.AUTO_OFFSET_RESET_CONFIG, "earliest");
    try (KafkaConsumer<String, String> consumer = new KafkaConsumer<>(props)) {
      consumer.subscribe(java.util.List.of(topic));
      Instant deadline = Instant.now().plus(timeout);
      while (Instant.now().isBefore(deadline)) {
        ConsumerRecords<String, String> records = consumer.poll(Duration.ofMillis(500));
        for (ConsumerRecord<String, String> record : records) {
          if (vin.equals(record.key())) {
            return mapper.readTree(record.value());
          }
        }
      }
      return null;
    }
  }

  private static void await(String what, BooleanSupplier condition, Duration timeout)
      throws InterruptedException {
    Instant deadline = Instant.now().plus(timeout);
    while (Instant.now().isBefore(deadline)) {
      if (condition.getAsBoolean()) {
        return;
      }
      Thread.sleep(250);
    }
    throw new AssertionError("Timed out waiting for " + what);
  }
}
