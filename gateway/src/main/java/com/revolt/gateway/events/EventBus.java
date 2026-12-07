package com.revolt.gateway.events;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.config.EventsProperties;
import java.util.Deque;
import java.util.List;
import java.util.concurrent.ConcurrentLinkedDeque;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

/**
 * One bus for the three §10 topics and the browser's SSE feed.
 *
 * <p>Kafka is the durable path; the in-process {@link SseHub} is the live path. Both receive the
 * same envelope, so the Orchestration page shows exactly what producers and consumers exchanged.
 */
@Service
public class EventBus {

  private static final Logger log = LoggerFactory.getLogger(EventBus.class);

  private final KafkaTemplate<String, String> kafka;
  private final ObjectMapper objectMapper;
  private final SseHub hub;
  private final EventsProperties properties;

  public EventBus(
      KafkaTemplate<String, String> kafka,
      ObjectMapper objectMapper,
      SseHub hub,
      EventsProperties properties) {
    this.kafka = kafka;
    this.objectMapper = objectMapper;
    this.hub = hub;
    this.properties = properties;
  }

  /** Publishes to a topic when the broker-backed flow is enabled. */
  public void send(String topic, EventEnvelope envelope) {
    if (!properties.enabled()) {
      return;
    }
    try {
      String json = objectMapper.writeValueAsString(envelope);
      kafka
          .send(topic, envelope.vin(), json)
          .whenComplete(
              (result, failure) -> {
                if (failure != null) {
                  log.warn(
                      "Could not publish {} for {} to {}: {}",
                      envelope.type(),
                      envelope.vin(),
                      topic,
                      failure.toString());
                }
              });
    } catch (Exception ex) {
      log.warn("Could not serialise event {}: {}", envelope.eventId(), ex.toString());
    }
  }

  /** Pushes an event to every connected browser and remembers it for the recent-events API. */
  public void broadcast(EventEnvelope envelope) {
    hub.broadcast(envelope);
  }

  public List<EventEnvelope> recent() {
    return hub.recent();
  }

  /**
   * The SSE registry: authenticated emitters that receive every event, a 20 s comment heartbeat to
   * keep proxies from closing idle connections, and the last 200 events for page reloads.
   */
  @Service
  public static class SseHub {

    private static final Logger log = LoggerFactory.getLogger(SseHub.class);
    private static final int HISTORY = 200;

    private final CopyOnWriteArrayList<SseEmitter> emitters = new CopyOnWriteArrayList<>();
    private final Deque<EventEnvelope> history = new ConcurrentLinkedDeque<>();
    private final ObjectMapper objectMapper;
    private final ScheduledExecutorService heartbeat =
        Executors.newSingleThreadScheduledExecutor(
            runnable -> {
              Thread thread = new Thread(runnable, "sse-heartbeat");
              thread.setDaemon(true);
              return thread;
            });

    public SseHub(ObjectMapper objectMapper) {
      this.objectMapper = objectMapper;
      heartbeat.scheduleAtFixedRate(this::ping, 20, 20, TimeUnit.SECONDS);
    }

    public SseEmitter register() {
      SseEmitter emitter = new SseEmitter(0L);
      emitter.onCompletion(() -> emitters.remove(emitter));
      emitter.onTimeout(() -> emitters.remove(emitter));
      emitter.onError(error -> emitters.remove(emitter));
      emitters.add(emitter);
      try {
        emitter.send(SseEmitter.event().comment("connected"));
      } catch (Exception ignored) {
        emitters.remove(emitter);
      }
      return emitter;
    }

    public void broadcast(EventEnvelope envelope) {
      remember(envelope);
      if (emitters.isEmpty()) {
        return;
      }
      String json;
      try {
        json = objectMapper.writeValueAsString(envelope);
      } catch (Exception ex) {
        log.warn("Could not serialise {} for SSE: {}", envelope.eventId(), ex.toString());
        return;
      }
      for (SseEmitter emitter : emitters) {
        try {
          emitter.send(SseEmitter.event().name("battery").data(json));
        } catch (Exception ex) {
          emitters.remove(emitter);
          try {
            emitter.completeWithError(ex);
          } catch (Exception ignored) {
            // already gone
          }
        }
      }
    }

    public List<EventEnvelope> recent() {
      return List.copyOf(history);
    }

    private void remember(EventEnvelope envelope) {
      history.addLast(envelope);
      while (history.size() > HISTORY) {
        history.pollFirst();
      }
    }

    private void ping() {
      for (SseEmitter emitter : emitters) {
        try {
          emitter.send(SseEmitter.event().comment("keep-alive"));
        } catch (Exception ex) {
          emitters.remove(emitter);
        }
      }
    }
  }
}
