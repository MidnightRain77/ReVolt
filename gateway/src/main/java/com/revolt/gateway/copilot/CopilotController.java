package com.revolt.gateway.copilot;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.appraisal.AppraisalRepository;
import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.timeline.TimelineState;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import java.io.IOException;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

/**
 * Authenticated proxy for the read-only copilot (CLAUDE.md §10, §15).
 *
 * <p>The browser cannot call the ml-service directly: the gateway authenticates the appraiser,
 * applies its rate limit, attaches the stored appraisal (and its original request for hypothetical
 * re-runs), then forwards the ml-service's Server-Sent Events unchanged. The copilot has no write
 * path — there is nothing here that can change a price, route or alert.
 */
@RestController
@RequestMapping(path = "/api/copilot")
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Copilot", description = "Read-only explanation copilot, streamed as SSE")
public class CopilotController {

  private static final Logger log = LoggerFactory.getLogger(CopilotController.class);
  private static final long TIMEOUT_MS = 120_000;

  private final MlClient mlClient;
  private final VehicleService vehicles;
  private final AppraisalRepository appraisals;
  private final TimelineStateRepository timelines;
  private final ObjectMapper objectMapper;

  public CopilotController(
      MlClient mlClient,
      VehicleService vehicles,
      AppraisalRepository appraisals,
      TimelineStateRepository timelines,
      ObjectMapper objectMapper) {
    this.mlClient = mlClient;
    this.vehicles = vehicles;
    this.appraisals = appraisals;
    this.timelines = timelines;
    this.objectMapper = objectMapper;
  }

  @PostMapping(value = "/chat", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
  @Operation(
      summary = "Ask the read-only copilot",
      description =
          "Streams meta/tool/delta/done events. The context is the latest stored appraisal for "
              + "the VIN plus its original request, so tools read exactly what was scored.")
  public SseEmitter chat(@Valid @RequestBody CopilotChatRequest body) {
    Vehicle vehicle = vehicles.requireVehicle(body.vin());
    ObjectNode upstream = objectMapper.createObjectNode();
    ArrayNode messages = upstream.putArray("messages");
    for (Message message : body.messages()) {
      ObjectNode node = messages.addObject();
      node.put("role", message.role());
      node.put("content", message.content());
    }
    upstream.set("vin_context", context(vehicle));

    SseEmitter emitter = new SseEmitter(TIMEOUT_MS);
    mlClient
        .copilotStream(upstream)
        .subscribe(
            event -> forward(emitter, event),
            error -> {
              log.warn("copilot stream failed for {}: {}", body.vin(), error.toString());
              emitter.completeWithError(error);
            },
            emitter::complete);
    return emitter;
  }

  private void forward(SseEmitter emitter, ServerSentEvent<String> event) {
    try {
      String data = event.data() == null ? "" : event.data();
      emitter.send(
          SseEmitter.event().name(event.event() == null ? "message" : event.event()).data(data));
    } catch (IOException | IllegalStateException ex) {
      // The browser went away mid-stream; stop forwarding rather than logging per event.
      emitter.completeWithError(ex);
    }
  }

  private ObjectNode context(Vehicle vehicle) {
    ObjectNode context = objectMapper.createObjectNode();
    context.put("vin", vehicle.getVin());

    Appraisal appraisal =
        appraisals.findFirstByVehicleVinOrderByCreatedAtDesc(vehicle.getVin()).orElse(null);
    if (appraisal != null) {
      context.set("appraisal", appraisal.getPayload());
      if (appraisal.getRequest() != null) {
        context.set("appraisal_input", appraisal.getRequest());
        JsonNode forecast = appraisal.getPayload().path("forecast");
        TimelineState state = timelines.findById(vehicle.getId()).orElse(null);
        if (state != null) {
          ObjectNode timeline = context.putObject("timeline");
          timeline.put("t", state.getT());
          timeline.put("soh", state.getSoh());
          timeline.put("rate", state.getRate());
          timeline.put("updatedAt", state.getUpdatedAt().toString());
          timeline.set("forecast", forecast);
        }
      }
    }
    return context;
  }

  /** One chat turn. */
  public record Message(@NotBlank String role, @NotBlank String content) {}

  /** A conversation about one vehicle. */
  public record CopilotChatRequest(@NotBlank String vin, @NotEmpty List<@Valid Message> messages) {}
}
