package com.revolt.gateway.appraisal;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Explanation endpoints (CLAUDE.md §10, §15). */
@RestController
@RequestMapping(path = "/api/appraisals", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Explanations", description = "Plain-language explanations of a stored appraisal")
public class ExplainController {

  private final ExplainService explanations;

  public ExplainController(ExplainService explanations) {
    this.explanations = explanations;
  }

  @PostMapping("/{id}/explain")
  @Operation(
      summary = "Explain a stored appraisal",
      description =
          "Sends the stored appraisal JSON to the ml-service and stores the returned text. "
              + "The numeric guardrail runs there; guardrailTriggered reports a rejected answer.")
  public ExplainService.ExplainView explain(
      @PathVariable UUID id,
      @RequestParam(name = "audience", defaultValue = "appraiser") String audience,
      Authentication authentication) {
    return explanations.explain(id, audience, authentication.getName());
  }
}
