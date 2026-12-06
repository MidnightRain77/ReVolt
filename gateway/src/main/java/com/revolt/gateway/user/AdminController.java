package com.revolt.gateway.user;

import com.revolt.gateway.config.DemoProperties;
import com.revolt.gateway.evidence.EvidenceRepository;
import com.revolt.gateway.vehicle.VehicleRepository;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * ADMIN-only surface (CLAUDE.md §13: ADMIN has everything, including demo controls).
 *
 * <p>The demo toggle is read-only here: what data the demo seeds is part of the demo-data phase, so
 * this endpoint reports the mode and the current counts instead of mutating anything.
 */
@RestController
@RequestMapping(path = "/api/admin", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasRole('ADMIN')")
@Tag(name = "Admin", description = "Operator accounts and demo controls (ADMIN only)")
public class AdminController {

  private final UserRepository users;
  private final VehicleRepository vehicles;
  private final EvidenceRepository evidence;
  private final DemoProperties demoProperties;

  public AdminController(
      UserRepository users,
      VehicleRepository vehicles,
      EvidenceRepository evidence,
      DemoProperties demoProperties) {
    this.users = users;
    this.vehicles = vehicles;
    this.evidence = evidence;
    this.demoProperties = demoProperties;
  }

  @GetMapping("/users")
  @Operation(summary = "List operator accounts")
  public List<UserResponse> listUsers() {
    return users.findAllByOrderByRoleAscEmailAsc().stream().map(UserResponse::from).toList();
  }

  @GetMapping("/demo/status")
  @Operation(summary = "Report demo mode and the synthetic fleet size")
  public DemoStatusResponse demoStatus() {
    return new DemoStatusResponse(demoProperties.demoMode(), vehicles.count(), evidence.count());
  }

  /** Demo-mode report; counts describe stored rows, synthetic or not. */
  public record DemoStatusResponse(boolean demoMode, long vehicles, long evidence) {}
}
