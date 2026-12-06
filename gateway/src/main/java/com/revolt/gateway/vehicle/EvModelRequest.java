package com.revolt.gateway.vehicle;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;

/**
 * Catalogue data a vehicle can carry (CLAUDE.md §6 {@code ev_model}).
 *
 * <p>Every field is reference data supplied by the dealer or the catalogue import; {@code source}
 * must say where it came from ({@code assumption — verify} is acceptable and expected for prototype
 * values).
 */
public record EvModelRequest(
    @NotBlank @Size(max = 64) String make,
    @NotBlank @Size(max = 64) String model,
    @Min(1990) @Max(2100) Integer yearFrom,
    @Min(1990) @Max(2100) Integer yearTo,
    @NotNull @DecimalMin("1.0") @Schema(examples = "77.4") BigDecimal usableKwh,
    @NotNull Chemistry chemistry,
    @NotNull @Min(1) @Max(30) Integer warrantyYears,
    @NotNull @Min(1) Integer warrantyMiles,
    @NotNull @DecimalMin("0") @DecimalMax("100") BigDecimal warrantySohFloorPct,
    @NotNull @DecimalMin("1") BigDecimal msrpUsd,
    @NotNull @DecimalMin("0") BigDecimal packReplacementCostUsd,
    @NotBlank @Size(max = 256) String source) {}
