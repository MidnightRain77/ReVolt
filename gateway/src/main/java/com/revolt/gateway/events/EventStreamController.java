package com.revolt.gateway.events;

import java.util.List;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

/** The browser's live feed (CLAUDE.md §10 {@code GET /stream}). */
@RestController
@RequestMapping("/api")
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
public class EventStreamController {

  private final EventBus.SseHub hub;

  public EventStreamController(EventBus.SseHub hub) {
    this.hub = hub;
  }

  @GetMapping(path = "/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
  public SseEmitter stream() {
    return hub.register();
  }

  /** Recent envelopes so the Orchestration page is useful immediately after a reload. */
  @GetMapping(path = "/events/recent", produces = MediaType.APPLICATION_JSON_VALUE)
  public List<EventEnvelope> recent() {
    return hub.recent();
  }
}
