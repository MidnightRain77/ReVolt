package com.revolt.gateway.vehicle;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Vehicle registry (CLAUDE.md §10: {@code GET/POST /vehicles}, {@code GET /vehicles/{vin}}). */
@RestController
@RequestMapping(path = "/api/vehicles", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
@Tag(name = "Vehicles", description = "Register and read appraised vehicles")
public class VehicleController {

  private final VehicleService vehicleService;

  public VehicleController(VehicleService vehicleService) {
    this.vehicleService = vehicleService;
  }

  @GetMapping
  @Operation(summary = "List vehicles ordered by VIN")
  public List<VehicleResponse> list() {
    return vehicleService.list();
  }

  @GetMapping("/{vin}")
  @Operation(summary = "Read one vehicle by VIN")
  public VehicleResponse get(@PathVariable String vin) {
    return vehicleService.get(vin);
  }

  @PostMapping(consumes = MediaType.APPLICATION_JSON_VALUE)
  @ResponseStatus(HttpStatus.CREATED)
  @Operation(summary = "Register a vehicle (APPRAISER, MANAGER, ADMIN)")
  public ResponseEntity<VehicleResponse> create(
      @Valid @RequestBody VehicleCreateRequest request, Authentication authentication) {
    VehicleResponse created = vehicleService.create(request, authentication.getName());
    return ResponseEntity.created(URI.create("/api/vehicles/" + created.vin())).body(created);
  }
}
