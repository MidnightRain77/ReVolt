package com.revolt.gateway.dashboard;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.io.IOException;
import java.io.InputStream;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * The held-out evaluation, served to the dealer dashboard's Impact panel (CLAUDE.md §11, §14).
 *
 * <p>{@code eval/run_eval.py} writes {@code eval/summary.json} and a byte-identical copy of it to
 * this module's resources. The gateway image builds from {@code gateway/} alone, so the generated
 * document has to live there for {@code GET /api/dashboard/eval-summary} to serve it without a
 * second source of truth: there is one generated file, and it is the same bytes in both places.
 *
 * <p>The numbers are a <strong>held-out, synthetic-fleet</strong> evaluation. They are read from
 * the resource as-is — no recomputation, no rounding, no invented fields — so the panel can only
 * show what the evaluation actually measured.
 */
@RestController
@RequestMapping(path = "/api/dashboard", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('MANAGER','ADMIN')")
@Tag(name = "Dashboard", description = "Portfolio KPIs (MANAGER, ADMIN)")
public class EvalSummaryController {

  private static final String RESOURCE = "eval-summary.json";

  private final JsonNode summary;

  public EvalSummaryController() {
    this.summary = loadSummary();
  }

  /** The evaluation report as JSON: ablation, calibration, offers, routes and impact. */
  @GetMapping("/eval-summary")
  @Operation(
      summary = "Held-out evaluation: accuracy, calibration, offer error, route confusion and ROI")
  public JsonNode evalSummary() {
    return summary;
  }

  private static JsonNode loadSummary() {
    try (InputStream in = new ClassPathResource(RESOURCE).getInputStream()) {
      return new ObjectMapper().readTree(in);
    } catch (IOException ex) {
      // A missing summary would leave the Impact panel silently empty: fail at startup instead.
      throw new IllegalStateException(
          RESOURCE + " is missing or unreadable — run `make eval` to generate it", ex);
    }
  }
}
