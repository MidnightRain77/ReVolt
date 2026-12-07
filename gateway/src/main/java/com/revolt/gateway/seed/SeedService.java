package com.revolt.gateway.seed;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.adapters.DmsRepairOrder;
import com.revolt.gateway.adapters.DmsRepairOrderRepository;
import com.revolt.gateway.appraisal.AppraisalService;
import com.revolt.gateway.config.SeedDataProperties;
import com.revolt.gateway.evidence.Evidence;
import com.revolt.gateway.evidence.EvidenceRepository;
import com.revolt.gateway.evidence.EvidenceType;
import com.revolt.gateway.vehicle.Chemistry;
import com.revolt.gateway.vehicle.ClimateZone;
import com.revolt.gateway.vehicle.EvModel;
import com.revolt.gateway.vehicle.EvModelRepository;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleRepository;
import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.Locale;
import java.util.Optional;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

/**
 * Imports the synthetic fleet and the four demo cars (CLAUDE.md §9, §11), then appraises them.
 *
 * <p>The file is written by {@code scripts/export_seed.py}: 300 fleet vehicles plus the demo cars,
 * their evidence and DMS repair orders. Imports are idempotent — a VIN that already exists is
 * skipped — so restarting the stack never duplicates a car or its evidence.
 */
@Service
public class SeedService {

  private static final Logger log = LoggerFactory.getLogger(SeedService.class);

  private final SeedDataProperties properties;
  private final EvModelRepository evModels;
  private final VehicleRepository vehicles;
  private final EvidenceRepository evidence;
  private final DmsRepairOrderRepository repairOrders;
  private final AppraisalService appraisals;
  private final com.revolt.gateway.ml.MlClient mlClient;
  private final ObjectMapper objectMapper;

  public SeedService(
      SeedDataProperties properties,
      EvModelRepository evModels,
      VehicleRepository vehicles,
      EvidenceRepository evidence,
      DmsRepairOrderRepository repairOrders,
      AppraisalService appraisals,
      com.revolt.gateway.ml.MlClient mlClient,
      ObjectMapper objectMapper) {
    this.properties = properties;
    this.evModels = evModels;
    this.vehicles = vehicles;
    this.evidence = evidence;
    this.repairOrders = repairOrders;
    this.appraisals = appraisals;
    this.mlClient = mlClient;
    this.objectMapper = objectMapper;
  }

  /** Imports the file, then appraises every seeded vehicle. Returns how many were created. */
  public int seed() {
    Path path = Path.of(properties.file());
    if (!Files.exists(path)) {
      log.warn("Seed file {} does not exist; skipping the fleet import", path.toAbsolutePath());
      return 0;
    }
    JsonNode root;
    try {
      root = objectMapper.readTree(Files.readAllBytes(path));
    } catch (IOException ex) {
      log.error("Could not read seed file {}", path.toAbsolutePath(), ex);
      return 0;
    }

    importEvModels(root.path("ev_models"));
    int created = importVehicles(root.path("vehicles"));

    waitForMlService();
    int appraised = 0;
    for (Vehicle vehicle : vehicles.findAllByOrderByVinAsc()) {
      try {
        appraisals.appraise(vehicle.getVin(), "seed");
        appraised++;
      } catch (RuntimeException ex) {
        // One bad car must not abort the whole import; the smoke script checks the demo three.
        log.warn("Could not appraise seeded vehicle {}: {}", vehicle.getVin(), ex.getMessage());
      }
    }
    log.info(
        "Seeded {} new vehicles ({} total), {} appraisals; all synthetic data is labelled as such",
        created,
        vehicles.count(),
        appraised);
    return created;
  }

  /**
   * Waits for the compute service before appraising the fleet. Compose starts both containers
   * together, so without this the first few hundred appraisals would fail and leave cars unscored.
   * Best effort: after two minutes the import continues and the failures are logged.
   */
  private void waitForMlService() {
    for (int attempt = 1; attempt <= 60; attempt++) {
      try {
        mlClient.cohort();
        return;
      } catch (RuntimeException ex) {
        try {
          Thread.sleep(2000);
        } catch (InterruptedException interrupted) {
          Thread.currentThread().interrupt();
          return;
        }
      }
    }
    log.warn("ml-service did not become reachable; appraisals will be skipped");
  }

  private void importEvModels(JsonNode rows) {
    for (JsonNode row : rows) {
      String make = row.path("make").asText();
      String model = row.path("model").asText();
      int yearFrom = row.path("year_from").asInt();
      if (evModels
          .findByMakeIgnoreCaseAndModelIgnoreCaseAndYearFrom(make, model, yearFrom)
          .isPresent()) {
        continue;
      }
      EvModel entity = new EvModel();
      entity.setMake(make);
      entity.setModel(model);
      entity.setYearFrom(yearFrom);
      entity.setYearTo(row.path("year_to").isNumber() ? row.path("year_to").asInt() : null);
      entity.setUsableKwh(decimal(row, "usable_kwh"));
      entity.setChemistry(Chemistry.valueOf(row.path("chemistry").asText("NMC")));
      entity.setWarrantyYears(row.path("warranty_years").asInt(8));
      entity.setWarrantyMiles(row.path("warranty_miles").asInt(100000));
      entity.setWarrantySohFloorPct(decimal(row, "warranty_soh_floor_pct"));
      entity.setMsrpUsd(decimal(row, "msrp_usd"));
      entity.setPackReplacementCostUsd(decimal(row, "pack_replacement_cost_usd"));
      entity.setSource(row.path("source").asText("synthetic fleet export"));
      evModels.save(entity);
    }
  }

  public int importVehicles(JsonNode rows) {
    int created = 0;
    java.util.List<EvModel> catalogue = evModels.findAll();
    for (JsonNode row : rows) {
      String vin = row.path("vin").asText().toUpperCase(Locale.ROOT);
      if (vin.isBlank() || vehicles.existsByVin(vin)) {
        continue;
      }
      EvModel model = resolveModel(row, catalogue);
      if (model == null) {
        log.warn("Seed row for {} has no matching EV model; skipped", vin);
        continue;
      }
      Vehicle vehicle = new Vehicle();
      vehicle.setVin(vin);
      vehicle.setEvModel(model);
      vehicle.setModelYear(row.path("model_year").asInt());
      vehicle.setOdometerMiles(row.path("odometer_miles").asInt());
      vehicle.setClimateZone(ClimateZone.valueOf(row.path("climate_zone").asText("MILD")));
      vehicle.setInServiceDate(LocalDate.parse(row.path("in_service_date").asText()));
      vehicle.setPackReplacedOn(optionalDate(row.path("pack_replaced_on")));
      vehicle.setLeaseEndMonths(
          row.path("lease_end_months").isNumber() ? row.path("lease_end_months").asInt() : null);
      vehicle.setSynthetic(row.path("is_synthetic").asBoolean(true));
      vehicles.save(vehicle);
      created++;

      JsonNode evidenceNode = row.path("evidence");
      importObd(vehicle, evidenceNode.path("obd"));
      importCharging(vehicle, evidenceNode.path("charge_sessions"));
      importServiceHistory(vehicle, evidenceNode.path("service_visits"), row.path("dms"));
    }
    return created;
  }

  private EvModel resolveModel(JsonNode row, java.util.List<EvModel> catalogue) {
    String id = row.path("ev_model_id").asText("");
    Optional<EvModel> byIdentity =
        catalogue.stream()
            .filter(
                model ->
                    (model.getMake() + "-" + model.getModel())
                        .toLowerCase(Locale.ROOT)
                        .replaceAll("[^a-z0-9]+", "-")
                        .replaceAll("(^-|-$)", "")
                        .equals(id))
            .findFirst();
    if (byIdentity.isPresent()) {
      return byIdentity.get();
    }
    return catalogue.stream()
        .filter(
            model ->
                model.getMake().equalsIgnoreCase(row.path("make").asText(""))
                    && model.getModel().equalsIgnoreCase(row.path("model").asText("")))
        .findFirst()
        .orElse(null);
  }

  private void importObd(Vehicle vehicle, JsonNode obd) {
    if (!obd.isObject() || !obd.path("soce_pct").isNumber()) {
      return;
    }
    Evidence row = new Evidence();
    row.setVehicle(vehicle);
    row.setType(EvidenceType.OBD_SNAPSHOT);
    row.setTier(EvidenceType.OBD_SNAPSHOT.tier());
    row.setPayload(obd);
    row.setSourceLabel("synthetic fleet (seed)");
    row.setCapturedAt(instant(obd.path("captured_at").asText(null)));
    row.setCreatedBy("seed");
    evidence.save(row);
  }

  private void importCharging(Vehicle vehicle, JsonNode sessions) {
    if (!sessions.isArray() || sessions.isEmpty()) {
      return;
    }
    var payload = objectMapper.createObjectNode();
    var rows = payload.putArray("sessions");
    String latest = null;
    for (JsonNode session : sessions) {
      var row = rows.addObject();
      double start = session.path("soc_start").asDouble();
      double end = session.path("soc_end").asDouble();
      row.put("session_id", session.path("session_id").asText());
      row.put("started_at", session.path("started_at").asText());
      row.put("soc_start", start);
      row.put("soc_end", end);
      row.put("delta_soc_pct", session.path("delta_soc_pct").asDouble(end - start));
      row.put("kwh_grid", session.path("kwh_grid").asDouble());
      row.put("charger_type", session.path("charger_type").asText("AC"));
      if (session.path("ambient_c").isNumber()) {
        row.put("ambient_c", session.path("ambient_c").asDouble());
      }
      latest = session.path("started_at").asText(null);
    }
    payload.put("row_count", sessions.size());

    Evidence row = new Evidence();
    row.setVehicle(vehicle);
    row.setType(EvidenceType.CHARGE_SESSIONS);
    row.setTier(EvidenceType.CHARGE_SESSIONS.tier());
    row.setPayload(payload);
    row.setSourceLabel("synthetic fleet (seed)");
    row.setCapturedAt(instant(latest));
    row.setCreatedBy("seed");
    evidence.save(row);
  }

  private void importServiceHistory(Vehicle vehicle, JsonNode visits, JsonNode dmsNode) {
    if (visits.isArray() && !visits.isEmpty()) {
      var payload = objectMapper.createObjectNode();
      payload.set("visits", visits);
      Evidence row = new Evidence();
      row.setVehicle(vehicle);
      row.setType(EvidenceType.SERVICE_HISTORY);
      row.setTier(EvidenceType.SERVICE_HISTORY.tier());
      row.setPayload(payload);
      row.setSourceLabel("synthetic fleet (seed)");
      row.setCapturedAt(instant(visits.get(visits.size() - 1).path("visited_at").asText(null)));
      row.setCreatedBy("seed");
      evidence.save(row);
    }

    boolean dms = dmsNode.isArray() && !dmsNode.isEmpty();
    JsonNode orders = dms ? dmsNode : visits;
    if (!orders.isArray()) {
      return;
    }
    int index = 0;
    for (JsonNode visit : orders) {
      index++;
      String number = "RO-" + vehicle.getVin().substring(13) + "-" + String.format("%03d", index);
      if (repairOrders.existsByVinAndRepairOrderNo(vehicle.getVin(), number)) {
        continue;
      }
      DmsRepairOrder order = new DmsRepairOrder();
      order.setVin(vehicle.getVin());
      order.setRepairOrderNo(number);
      order.setOpenedOn(LocalDate.parse(visit.path("visited_at").asText().substring(0, 10)));
      order.setOdometerMiles((int) Math.round(visit.path("odometer_miles").asDouble(0)));
      order.setRoType("BATTERY_HEALTH_CHECK");
      order.setDescription("MOCK DMS: service-lane OBD battery read");
      if (visit.path("soce_pct").isNumber()) {
        order.setSocePct(BigDecimal.valueOf(visit.path("soce_pct").asDouble()));
      }
      repairOrders.save(order);
    }
  }

  private static BigDecimal decimal(JsonNode row, String field) {
    double value = row.path(field).asDouble();
    return BigDecimal.valueOf(value);
  }

  private static LocalDate optionalDate(JsonNode node) {
    return node.isTextual() && !node.asText().isBlank() ? LocalDate.parse(node.asText()) : null;
  }

  private static Instant instant(String raw) {
    if (raw == null || raw.isBlank()) {
      return Instant.now();
    }
    try {
      return Instant.parse(raw);
    } catch (RuntimeException ignored) {
      try {
        return LocalDate.parse(raw.length() > 10 ? raw.substring(0, 10) : raw)
            .atStartOfDay(ZoneOffset.UTC)
            .toInstant();
      } catch (RuntimeException ex) {
        try {
          return LocalDateTime.parse(raw.replace(' ', 'T')).toInstant(ZoneOffset.UTC);
        } catch (RuntimeException also) {
          return Instant.now();
        }
      }
    }
  }
}
