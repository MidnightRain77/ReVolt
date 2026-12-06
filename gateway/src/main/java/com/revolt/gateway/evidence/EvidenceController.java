package com.revolt.gateway.evidence;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/** Evidence intake (CLAUDE.md §10: {@code POST /vehicles/{vin}/evidence}). */
@RestController
@RequestMapping(path = "/api/vehicles/{vin}/evidence")
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Evidence", description = "Upload battery evidence for a vehicle")
public class EvidenceController {

  private final EvidenceService evidenceService;

  public EvidenceController(EvidenceService evidenceService) {
    this.evidenceService = evidenceService;
  }

  @PostMapping(
      consumes = MediaType.APPLICATION_JSON_VALUE,
      produces = MediaType.APPLICATION_JSON_VALUE)
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(
      summary = "Upload JSON evidence",
      description =
          "Accepts OBD_SNAPSHOT, PARTNER_SCORE, SERVICE_HISTORY or RECALL. CHARGE_SESSIONS must "
              + "use the multipart CSV variant.")
  public EvidenceResponse createJson(
      @PathVariable String vin,
      @Valid @RequestBody EvidenceCreateRequest request,
      Authentication authentication) {
    return evidenceService.createJson(vin, request, authentication.getName());
  }

  @PostMapping(
      consumes = MediaType.MULTIPART_FORM_DATA_VALUE,
      produces = MediaType.APPLICATION_JSON_VALUE)
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(
      summary = "Upload charging sessions as CSV",
      description =
          "Columns: session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c "
              + "(the layout of data/demo/car2_charging.csv). Max 2 MB; every row is validated "
              + "and all bad rows are reported together with a 400.")
  public EvidenceResponse uploadChargeSessions(
      @PathVariable String vin,
      @RequestParam("file") MultipartFile file,
      @RequestParam(value = "source_label", required = false) String sourceLabel,
      @RequestParam(value = "captured_at", required = false) String capturedAt,
      Authentication authentication) {
    return evidenceService.createChargeSessionsCsv(
        vin, file, sourceLabel, capturedAt, authentication.getName());
  }
}
