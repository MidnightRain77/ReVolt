package com.revolt.gateway.vehicle;

import com.revolt.gateway.common.ValidVin;
import com.revolt.gateway.common.Vins;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PastOrPresent;
import java.time.LocalDate;
import java.util.UUID;

/**
 * A vehicle entering the appraisal lane (CLAUDE.md §6 {@code vehicle}).
 *
 * <p>Link catalogue data either by {@code evModelId} or inline with {@code evModel}; both are
 * optional so a dealer can register a VIN before its model is known (the appraisal then runs on the
 * prior alone and flags LOW_EVIDENCE).
 */
public record VehicleCreateRequest(
    @NotBlank
        @ValidVin
        @Schema(
            examples = "KM8KR8A1XNU900002",
            description = "17-character VIN with a valid ISO 3779 check digit")
        String vin,
    @Min(1990) @Max(2100) int modelYear,
    @Min(0) int odometerMiles,
    @NotNull ClimateZone climateZone,
    @NotNull @PastOrPresent LocalDate inServiceDate,
    LocalDate packReplacedOn,
    Boolean synthetic,
    UUID evModelId,
    @Valid EvModelRequest evModel) {

  /** Normalizes the VIN before Bean Validation runs on the record component. */
  public VehicleCreateRequest {
    vin = Vins.normalize(vin);
  }
}
