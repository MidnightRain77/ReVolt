package com.revolt.gateway.dashboard;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.appraisal.AppraisalRepository;
import com.revolt.gateway.vehicle.EvModel;
import com.revolt.gateway.vehicle.Vehicle;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Dealer dashboard aggregates (CLAUDE.md §10, §11 screen 5).
 *
 * <p>Counts by route, the average SoH with its CI, open alerts, and how much usable capacity stays
 * in first life versus what the router sends to second life. Every row is derived from the latest
 * stored appraisal per vehicle, so the dashboard agrees with what an appraiser sees on the car.
 */
@RestController
@RequestMapping(path = "/api/dashboard", produces = MediaType.APPLICATION_JSON_VALUE)
@PreAuthorize("hasAnyRole('MANAGER','ADMIN')")
@Tag(name = "Dashboard", description = "Portfolio KPIs (MANAGER, ADMIN)")
public class DashboardController {

  private final AppraisalRepository appraisals;
  private final AlertRepository alerts;
  private final ObjectMapper objectMapper;

  public DashboardController(
      AppraisalRepository appraisals, AlertRepository alerts, ObjectMapper objectMapper) {
    this.appraisals = appraisals;
    this.alerts = alerts;
    this.objectMapper = objectMapper;
  }

  @GetMapping("/portfolio")
  @org.springframework.transaction.annotation.Transactional(readOnly = true)
  @Operation(summary = "Portfolio KPIs over the latest appraisal per vehicle")
  public PortfolioResponse portfolio() {
    Map<java.util.UUID, Appraisal> latest = new LinkedHashMap<>();
    for (Appraisal appraisal : appraisals.findAllByOrderByCreatedAtDesc()) {
      latest.putIfAbsent(appraisal.getVehicle().getId(), appraisal);
    }

    Map<String, Integer> routeCounts = new LinkedHashMap<>();
    for (String route : List.of("CPO", "RETAIL", "WHOLESALE", "SECOND_LIFE")) {
      routeCounts.put(route, 0);
    }
    double sohSum = 0;
    double lowSum = 0;
    double highSum = 0;
    double firstLifeKwh = 0;
    double secondLifeKwh = 0;
    int synthetic = 0;
    List<RiskRow> risks = new ArrayList<>();

    for (Appraisal appraisal : latest.values()) {
      Vehicle vehicle = appraisal.getVehicle();
      String route = appraisal.getRoute() == null ? "UNROUTED" : appraisal.getRoute().name();
      routeCounts.merge(route, 1, Integer::sum);
      sohSum += appraisal.getSohMean().doubleValue();
      lowSum += appraisal.getCiLow().doubleValue();
      highSum += appraisal.getCiHigh().doubleValue();
      if (vehicle.isSynthetic()) {
        synthetic++;
      }

      EvModel model = vehicle.getEvModel();
      double kwh = model == null ? 0 : model.getUsableKwh().doubleValue();
      double energy = kwh * appraisal.getSohMean().doubleValue() / 100.0;
      if ("SECOND_LIFE".equals(route)) {
        secondLifeKwh += energy;
      } else {
        firstLifeKwh += energy;
      }

      risks.add(
          new RiskRow(
              vehicle.getVin(),
              scale(appraisal.getSohMean(), 3),
              scale(appraisal.getCiLow(), 3),
              scale(appraisal.getCiHigh(), 3),
              route,
              textList(appraisal.getFlags()),
              appraisal.getSohMean().doubleValue()));
    }

    int count = latest.size();
    List<RiskRow> topRisks =
        risks.stream()
            .sorted(Comparator.comparingDouble(RiskRow::sortKey))
            .limit(5)
            .map(
                row ->
                    new RiskRow(
                        row.vin(),
                        row.sohMean(),
                        row.ciLow(),
                        row.ciHigh(),
                        row.route(),
                        row.flags(),
                        0))
            .toList();

    return new PortfolioResponse(
        count,
        synthetic,
        count == 0 ? 0 : round(sohSum / count, 3),
        count == 0 ? 0 : round(lowSum / count, 3),
        count == 0 ? 0 : round(highSum / count, 3),
        routeCounts,
        alerts.countByStatus(AlertStatus.OPEN),
        round(firstLifeKwh, 2),
        round(secondLifeKwh, 2),
        topRisks);
  }

  @GetMapping("/inventory")
  @org.springframework.transaction.annotation.Transactional(readOnly = true)
  @Operation(summary = "One row per vehicle for the dashboard inventory table")
  public List<InventoryRow> inventory(
      @RequestParam(name = "limit", defaultValue = "500") int limit) {
    int capped = Math.max(1, Math.min(limit, 1000));
    Map<java.util.UUID, Long> openAlerts =
        alerts.findByStatusOrderByCreatedAtDesc(AlertStatus.OPEN).stream()
            .collect(
                Collectors.groupingBy(alert -> alert.getVehicle().getId(), Collectors.counting()));

    Map<java.util.UUID, Appraisal> latest = new LinkedHashMap<>();
    for (Appraisal appraisal : appraisals.findAllByOrderByCreatedAtDesc()) {
      latest.putIfAbsent(appraisal.getVehicle().getId(), appraisal);
    }

    return latest.values().stream()
        .limit(capped)
        .map(
            appraisal -> {
              Vehicle vehicle = appraisal.getVehicle();
              EvModel model = vehicle.getEvModel();
              String label =
                  model == null
                      ? vehicle.getVin()
                      : model.getMake() + " " + model.getModel() + " " + vehicle.getModelYear();
              return new InventoryRow(
                  vehicle.getVin(),
                  label,
                  vehicle.isSynthetic(),
                  appraisal.getSohMean(),
                  appraisal.getCiLow(),
                  appraisal.getCiHigh(),
                  appraisal.getRoute() == null ? "UNROUTED" : appraisal.getRoute().name(),
                  textList(appraisal.getFlags()),
                  openAlerts.getOrDefault(vehicle.getId(), 0L).intValue(),
                  appraisal.getCreatedAt());
            })
        .toList();
  }

  private List<String> textList(JsonNode node) {
    if (node == null || !node.isArray()) {
      return List.of();
    }
    return objectMapper.convertValue(node, new TypeReference<List<String>>() {});
  }

  private static BigDecimal scale(BigDecimal value, int digits) {
    return value.setScale(digits, RoundingMode.HALF_UP);
  }

  private static double round(double value, int digits) {
    return BigDecimal.valueOf(value).setScale(digits, RoundingMode.HALF_UP).doubleValue();
  }

  /** Portfolio KPIs; every SoH is paired with its CI (§2.2). */
  public record PortfolioResponse(
      int vehicles,
      int syntheticVehicles,
      double averageSohMean,
      double averageCiLow,
      double averageCiHigh,
      Map<String, Integer> routeCounts,
      long openAlerts,
      double kwhFirstLife,
      double kwhSecondLife,
      List<RiskRow> topRisks) {}

  /** One inventory row: the dashboard table's SoH, route, flags and open alerts per vehicle. */
  public record InventoryRow(
      String vin,
      String model,
      boolean synthetic,
      BigDecimal sohMean,
      BigDecimal ciLow,
      BigDecimal ciHigh,
      String route,
      List<String> flags,
      int openAlerts,
      Instant createdAt) {}

  /** The five lowest lower confidence bounds, with the route and flags that explain them. */
  public record RiskRow(
      String vin,
      BigDecimal sohMean,
      BigDecimal ciLow,
      BigDecimal ciHigh,
      String route,
      List<String> flags,
      double sortKey) {}
}
