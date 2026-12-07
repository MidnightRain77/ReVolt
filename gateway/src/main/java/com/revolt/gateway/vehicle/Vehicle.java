package com.revolt.gateway.vehicle;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import java.time.LocalDate;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

/** A used EV being appraised (CLAUDE.md §6 {@code vehicle}). The VIN is the only identifier. */
@Entity
@Table(name = "vehicle")
@Getter
@Setter
@NoArgsConstructor
public class Vehicle {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, unique = true, length = 17)
  private String vin;

  @ManyToOne(fetch = FetchType.LAZY)
  @JoinColumn(name = "ev_model_id")
  private EvModel evModel;

  @Column(name = "model_year", nullable = false)
  private int modelYear;

  @Column(name = "odometer_miles", nullable = false)
  private int odometerMiles;

  @Enumerated(EnumType.STRING)
  @Column(name = "climate_zone", nullable = false, length = 8)
  private ClimateZone climateZone;

  @Column(name = "in_service_date", nullable = false)
  private LocalDate inServiceDate;

  @Column(name = "pack_replaced_on")
  private LocalDate packReplacedOn;

  @Column(name = "is_synthetic", nullable = false)
  private boolean synthetic;

  /** Months until the lease ends, when leased; feeds §7.6 Path B (acquisition signal). */
  @Column(name = "lease_end_months")
  private Integer leaseEndMonths;
}
