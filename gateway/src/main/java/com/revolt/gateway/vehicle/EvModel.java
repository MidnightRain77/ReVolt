package com.revolt.gateway.vehicle;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

/**
 * The EV catalogue entry a vehicle points at (CLAUDE.md §6 {@code ev_model}).
 *
 * <p>Values here are reference data, not measurements: each row carries a {@code source} (a
 * citation or {@code assumption — verify}) so the jury can see where a battery size or warranty
 * term came from.
 */
@Entity
@Table(name = "ev_model")
@Getter
@Setter
@NoArgsConstructor
public class EvModel {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, length = 64)
  private String make;

  @Column(nullable = false, length = 64)
  private String model;

  @Column(name = "year_from", nullable = false)
  private int yearFrom;

  @Column(name = "year_to")
  private Integer yearTo;

  @Column(name = "usable_kwh", nullable = false, precision = 6, scale = 2)
  private BigDecimal usableKwh;

  @Enumerated(EnumType.STRING)
  @Column(nullable = false, length = 8)
  private Chemistry chemistry;

  @Column(name = "warranty_years", nullable = false)
  private int warrantyYears;

  @Column(name = "warranty_miles", nullable = false)
  private int warrantyMiles;

  @Column(name = "warranty_soh_floor_pct", nullable = false, precision = 4, scale = 1)
  private BigDecimal warrantySohFloorPct;

  @Column(name = "msrp_usd", nullable = false, precision = 10, scale = 2)
  private BigDecimal msrpUsd;

  @Column(name = "pack_replacement_cost_usd", nullable = false, precision = 10, scale = 2)
  private BigDecimal packReplacementCostUsd;

  @Column(nullable = false, length = 256)
  private String source;
}
