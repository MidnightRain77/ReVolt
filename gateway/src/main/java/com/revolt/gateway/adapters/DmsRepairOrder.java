package com.revolt.gateway.adapters;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

/**
 * A repair order from the dealer management system (CLAUDE.md §10 DMS feed).
 *
 * <p>MOCK: rows are seeded from the synthetic service history, so the appraisal's service-lane
 * timeline and OBD history come from the same "system of record" a real Tekion DMS would supply.
 */
@Entity
@Table(name = "dms_repair_order")
@Getter
@Setter
@NoArgsConstructor
public class DmsRepairOrder {

  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, length = 17)
  private String vin;

  @Column(name = "repair_order_no", nullable = false, length = 32)
  private String repairOrderNo;

  @Column(name = "opened_on", nullable = false)
  private LocalDate openedOn;

  @Column(name = "odometer_miles", nullable = false)
  private int odometerMiles;

  @Column(name = "ro_type", nullable = false, length = 32)
  private String roType;

  @Column(nullable = false, length = 256)
  private String description;

  /** The service-lane OBD read, when this visit recorded one. */
  @Column(name = "soce_pct", precision = 5, scale = 2)
  private BigDecimal socePct;
}
