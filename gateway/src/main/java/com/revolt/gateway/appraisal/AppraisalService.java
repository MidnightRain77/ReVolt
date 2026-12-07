package com.revolt.gateway.appraisal;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.adapters.AcquisitionLeadRequest;
import com.revolt.gateway.adapters.BookValue;
import com.revolt.gateway.adapters.DmsAdapter;
import com.revolt.gateway.adapters.DmsRepairOrder;
import com.revolt.gateway.adapters.RecallAdapter;
import com.revolt.gateway.adapters.RecallLookup;
import com.revolt.gateway.adapters.RecallQuery;
import com.revolt.gateway.adapters.VAutoAdapter;
import com.revolt.gateway.adapters.VehicleAcquisitionAdapter;
import com.revolt.gateway.alert.Alert;
import com.revolt.gateway.alert.AlertRepository;
import com.revolt.gateway.alert.AlertStatus;
import com.revolt.gateway.alert.AlertType;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.ConflictException;
import com.revolt.gateway.config.AppraisalProperties;
import com.revolt.gateway.evidence.Evidence;
import com.revolt.gateway.evidence.EvidenceRepository;
import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.ml.MlDtos;
import com.revolt.gateway.reference.CohortService;
import com.revolt.gateway.timeline.TimelineState;
import com.revolt.gateway.timeline.TimelineStateRepository;
import com.revolt.gateway.vehicle.EvModel;
import com.revolt.gateway.vehicle.Vehicle;
import com.revolt.gateway.vehicle.VehicleService;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Orchestrates a full appraisal (CLAUDE.md §4, §7, §10).
 *
 * <p>It gathers what the vehicle record and its evidence hold, asks the MOCK Tekion adapters for
 * the book value, the DMS service history and the recall state, takes the cohort {@code SoH_ref}
 * from the cached reference table, and sends one request to the stateless ml-service. The answer is
 * stored with everything §13 requires for audit — model version, config hash, evidence ids, actor —
 * plus the Kalman state, new service-lane alerts and, when Path B fires, an acquisition lead.
 *
 * <p>The gateway never recomputes SoH or the offer: the ml-service is the only place those numbers
 * are produced (§2.5, §7).
 */
@Service
public class AppraisalService {

  private static final Logger log = LoggerFactory.getLogger(AppraisalService.class);
  private static final double DAYS_PER_YEAR = 365.25;

  private final VehicleService vehicles;
  private final EvidenceRepository evidence;
  private final AppraisalRepository appraisals;
  private final AlertRepository alerts;
  private final TimelineStateRepository timelines;
  private final AuditService auditService;
  private final MlClient mlClient;
  private final VAutoAdapter vAuto;
  private final DmsAdapter dms;
  private final RecallAdapter recalls;
  private final VehicleAcquisitionAdapter acquisition;
  private final CohortService cohort;
  private final ObjectMapper objectMapper;
  private final AppraisalProperties properties;

  public AppraisalService(
      VehicleService vehicles,
      EvidenceRepository evidence,
      AppraisalRepository appraisals,
      AlertRepository alerts,
      TimelineStateRepository timelines,
      AuditService auditService,
      MlClient mlClient,
      VAutoAdapter vAuto,
      DmsAdapter dms,
      RecallAdapter recalls,
      VehicleAcquisitionAdapter acquisition,
      CohortService cohort,
      ObjectMapper objectMapper,
      AppraisalProperties properties) {
    this.vehicles = vehicles;
    this.evidence = evidence;
    this.appraisals = appraisals;
    this.alerts = alerts;
    this.timelines = timelines;
    this.auditService = auditService;
    this.mlClient = mlClient;
    this.vAuto = vAuto;
    this.dms = dms;
    this.recalls = recalls;
    this.acquisition = acquisition;
    this.cohort = cohort;
    this.objectMapper = objectMapper;
    this.properties = properties;
  }

  /** Runs and stores one appraisal for {@code vin}. */
  @Transactional
  public AppraisalView appraise(String vin, String actor) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    EvModel model = vehicle.getEvModel();
    if (model == null) {
      throw new ConflictException(
          "Vehicle " + vehicle.getVin() + " has no EV model; register it with a catalogue model");
    }

    LocalDate asOf = LocalDate.now();
    double ageYears = ageYears(vehicle, asOf);
    List<Evidence> rows = evidence.findByVehicleVinOrderByCapturedAtDesc(vehicle.getVin());
    EvidenceIn built = buildEvidence(rows, dms.repairOrders(vehicle.getVin()));
    RecallLookup recall =
        recalls.lookup(
            new RecallQuery(
                vehicle.getVin(),
                model.getMake(),
                model.getModel(),
                vehicle.getModelYear(),
                vehicle.isSynthetic()));

    BookValue book = vAuto.bookValue(model, ageYears, vehicle.getOdometerMiles());
    String modelKey = modelKey(model);
    double sohRef = cohort.sohRef(modelKey, ageYears);

    MlDtos.SpecIn spec =
        new MlDtos.SpecIn(
            modelKey,
            model.getChemistry().name(),
            model.getUsableKwh().doubleValue(),
            model.getMsrpUsd().doubleValue(),
            model.getPackReplacementCostUsd().doubleValue(),
            annualMiles(vehicle, ageYears),
            dcfcShare(built.sessions()),
            properties.defaultAvgParkedSoc(),
            vehicle.getLeaseEndMonths(),
            recall.hasBatteryRecall() || uploadedRecallOpen(rows),
            new MlDtos.WarrantyIn(
                model.getWarrantyYears(),
                model.getWarrantyMiles(),
                model.getWarrantySohFloorPct().doubleValue(),
                vehicle.getInServiceDate().plusYears(model.getWarrantyYears())));

    MlDtos.AppraisalRequest request =
        new MlDtos.AppraisalRequest(
            asOf,
            new MlDtos.VehicleIn(
                vehicle.getVin(),
                vehicle.getModelYear(),
                vehicle.getOdometerMiles(),
                vehicle.getClimateZone().name(),
                vehicle.getInServiceDate(),
                vehicle.getPackReplacedOn(),
                vehicle.isSynthetic()),
            spec,
            built.evidence(),
            book.vBookUsd().doubleValue(),
            sohRef);

    MlDtos.AppraisalResponse response = mlClient.appraise(request);

    Appraisal appraisal = persist(vehicle, response, request, rows, actor);
    storeTimeline(vehicle, response, ageYears);
    List<Alert> raised = storeAlerts(vehicle, response);
    sendAcquisitionLead(vehicle, appraisal, response, raised);

    Map<String, Object> details = new LinkedHashMap<>();
    details.put("vin", vehicle.getVin());
    details.put("route", response.route().route());
    details.put("sohMean", round(response.fusion().sohMean(), 3));
    details.put("sigma", round(response.fusion().sigma(), 4));
    details.put("evidenceCount", rows.size());
    details.put("modelVersion", response.modelVersion());
    details.put("bookValueMock", book.mock());
    details.put("recallSource", recall.source());
    auditService.record(
        actor, AuditAction.APPRAISAL_CREATE, "APPRAISAL", appraisal.getId().toString(), details);

    return AppraisalView.from(appraisal);
  }

  /** The latest stored appraisal, or 404 when the vehicle has never been appraised. */
  @Transactional(readOnly = true)
  public AppraisalView latest(String vin) {
    Vehicle vehicle = vehicles.requireVehicle(vin);
    return appraisals
        .findFirstByVehicleVinOrderByCreatedAtDesc(vehicle.getVin())
        .map(AppraisalView::from)
        .orElseThrow(
            () ->
                new com.revolt.gateway.common.NotFoundException(
                    "No appraisal for VIN " + vehicle.getVin()));
  }

  @Transactional(readOnly = true)
  public Appraisal requireAppraisal(UUID id) {
    return appraisals
        .findById(id)
        .orElseThrow(
            () -> new com.revolt.gateway.common.NotFoundException("No appraisal with id " + id));
  }

  private Appraisal persist(
      Vehicle vehicle,
      MlDtos.AppraisalResponse response,
      MlDtos.AppraisalRequest request,
      List<Evidence> rows,
      String actor) {
    Appraisal appraisal = new Appraisal();
    appraisal.setVehicle(vehicle);
    appraisal.setCreatedBy(actor);
    appraisal.setModelVersion(response.modelVersion());
    appraisal.setConfigHash(response.configHash());
    appraisal.setSohMean(round(response.fusion().sohMean(), 3));
    appraisal.setSohSigma(round(response.fusion().sigma(), 4));
    appraisal.setCiLow(round(response.fusion().ci90().low(), 3));
    appraisal.setCiHigh(round(response.fusion().ci90().high(), 3));
    appraisal.setFlags(objectMapper.valueToTree(response.flags()));
    appraisal.setContributions(objectMapper.valueToTree(response.fusion().contributions()));
    appraisal.setForecast(objectMapper.valueToTree(response.forecast()));
    appraisal.setOffer(objectMapper.valueToTree(response.offer()));
    appraisal.setRoute(Route.valueOf(response.route().route()));
    appraisal.setEvidenceIds(
        objectMapper.valueToTree(rows.stream().map(row -> row.getId().toString()).toList()));
    appraisal.setPayload(objectMapper.valueToTree(response));
    appraisal.setRequest(objectMapper.valueToTree(request));
    return appraisals.save(appraisal);
  }

  private void storeTimeline(Vehicle vehicle, MlDtos.AppraisalResponse response, double ageYears) {
    TimelineState state = timelines.findById(vehicle.getId()).orElseGet(TimelineState::new);
    double sigma = response.fusion().sigma();
    double rate = rateFromForecast(response);
    state.setVehicleId(vehicle.getId());
    state.setT(BigDecimal.valueOf(ageYears).setScale(4, RoundingMode.HALF_UP));
    state.setSoh(round(response.fusion().sohMean(), 3));
    state.setRate(round(rate, 3));
    state.setCov(
        objectMapper.valueToTree(
            List.of(List.of(round(sigma * sigma, 6), 0.0), List.of(0.0, 1.0))));
    state.setUpdatedAt(Instant.now());
    timelines.save(state);
  }

  private List<Alert> storeAlerts(Vehicle vehicle, MlDtos.AppraisalResponse response) {
    List<Alert> raised = new ArrayList<>();
    for (MlDtos.AlertOut alert : response.alerts()) {
      AlertType type;
      try {
        type = AlertType.valueOf(alert.kind());
      } catch (IllegalArgumentException ex) {
        log.warn(
            "ml-service returned unknown alert kind {} for {}", alert.kind(), vehicle.getVin());
        continue;
      }
      if (alerts.existsByVehicleIdAndTypeAndStatus(vehicle.getId(), type, AlertStatus.OPEN)) {
        continue;
      }
      Alert entity = new Alert();
      entity.setVehicle(vehicle);
      entity.setType(type);
      Map<String, Object> payload = new LinkedHashMap<>();
      payload.put("message", alert.message());
      if (alert.value() != null) {
        payload.put("value", alert.value());
      }
      entity.setPayload(objectMapper.valueToTree(payload));
      entity.setStatus(AlertStatus.OPEN);
      raised.add(alerts.save(entity));
    }
    return raised;
  }

  private void sendAcquisitionLead(
      Vehicle vehicle, Appraisal appraisal, MlDtos.AppraisalResponse response, List<Alert> raised) {
    boolean signal =
        raised.stream().anyMatch(alert -> alert.getType() == AlertType.ACQUISITION_SIGNAL);
    if (!signal) {
      return;
    }
    AcquisitionLeadRequest lead =
        new AcquisitionLeadRequest(
            vehicle.getVin(),
            appraisal.getId().toString(),
            response.route().route(),
            response.fusion().sohMean(),
            response.fusion().lcb(),
            response.offer().offerUsd(),
            vehicle.getLeaseEndMonths(),
            "ACQUISITION_SIGNAL",
            vehicle.isSynthetic(),
            "MOCK vAuto / ReVolt appraisal",
            Instant.now());
    String vehicleId = vehicle.getId().toString();

    // The receiver validates the appraisal id against the database, so the lead must be sent only
    // after this transaction commits — otherwise the FK check sees no appraisal and answers 500.
    Runnable deliver =
        () -> {
          try {
            acquisition.send(lead);
            auditService.record(
                "system",
                AuditAction.ACQUISITION_LEAD_SENT,
                "VEHICLE",
                vehicleId,
                Map.of("vin", lead.vin(), "appraisalId", lead.appraisalId()));
          } catch (RuntimeException ex) {
            // A partner webhook being down must never lose the appraisal.
            log.warn(
                "Could not deliver the acquisition lead for {}: {}", lead.vin(), ex.toString());
          }
        };

    if (org.springframework.transaction.support.TransactionSynchronizationManager
        .isSynchronizationActive()) {
      org.springframework.transaction.support.TransactionSynchronizationManager
          .registerSynchronization(
              new org.springframework.transaction.support.TransactionSynchronization() {
                @Override
                public void afterCommit() {
                  deliver.run();
                }
              });
    } else {
      deliver.run();
    }
  }

  // ------------------------------------------------------------------ evidence

  private record EvidenceIn(MlDtos.EvidenceIn evidence, List<MlDtos.ChargeSessionIn> sessions) {}

  private EvidenceIn buildEvidence(List<Evidence> rows, List<DmsRepairOrder> repairOrders) {
    MlDtos.ObdIn obd = null;
    List<MlDtos.ChargeSessionIn> sessions = new ArrayList<>();
    List<MlDtos.ServiceVisitIn> visits = new ArrayList<>();
    MlDtos.PartnerIn partner = null;

    for (Evidence row : rows) {
      switch (row.getType()) {
        case OBD_SNAPSHOT -> {
          if (obd == null) {
            obd = obd(row.getPayload());
          }
        }
        case CHARGE_SESSIONS -> sessions.addAll(chargeSessions(row.getPayload()));
        case SERVICE_HISTORY -> visits.addAll(serviceVisits(row.getPayload()));
        case PARTNER_SCORE -> {
          if (partner == null) {
            partner = partner(row.getPayload());
          }
        }
        case RECALL -> {
          // The recall state is read separately (NhtsaRecallAdapter) below.
        }
      }
    }
    for (DmsRepairOrder order : repairOrders) {
      if (order.getSocePct() != null) {
        visits.add(
            new MlDtos.ServiceVisitIn(
                order.getOpenedOn(), order.getSocePct().doubleValue(), order.getOdometerMiles()));
      }
    }
    List<MlDtos.ServiceVisitIn> deduped =
        visits.stream()
            .collect(
                java.util.stream.Collectors.toMap(
                    visit -> visit.visitedAt() + "|" + Math.round(visit.socePct() * 100.0),
                    visit -> visit,
                    (first, second) -> first,
                    java.util.LinkedHashMap::new))
            .values()
            .stream()
            .sorted(java.util.Comparator.comparing(MlDtos.ServiceVisitIn::visitedAt))
            .toList();

    return new EvidenceIn(
        new MlDtos.EvidenceIn(obd, List.copyOf(sessions), deduped, partner), List.copyOf(sessions));
  }

  private MlDtos.ObdIn obd(JsonNode payload) {
    JsonNode soce = payload.path("soce_pct");
    if (!soce.isNumber()) {
      return null;
    }
    List<Double> voltages = null;
    JsonNode cells = payload.path("cell_voltages_v");
    if (cells.isArray() && !cells.isEmpty()) {
      voltages = new ArrayList<>();
      for (JsonNode cell : cells) {
        voltages.add(cell.asDouble());
      }
    }
    JsonNode temp = payload.path("pack_temp_c");
    return new MlDtos.ObdIn(soce.asDouble(), voltages, temp.isNumber() ? temp.asDouble() : null);
  }

  private List<MlDtos.ChargeSessionIn> chargeSessions(JsonNode payload) {
    List<MlDtos.ChargeSessionIn> sessions = new ArrayList<>();
    JsonNode rows = payload.path("sessions");
    if (!rows.isArray()) {
      return sessions;
    }
    for (JsonNode row : rows) {
      double delta =
          row.path("delta_soc_pct")
              .asDouble(row.path("soc_end").asDouble() - row.path("soc_start").asDouble());
      double kwh = row.path("kwh_grid").asDouble();
      String charger = row.path("charger_type").asText("AC");
      if (delta <= 0 || kwh <= 0) {
        continue;
      }
      sessions.add(
          new MlDtos.ChargeSessionIn(
              delta,
              kwh,
              charger.equalsIgnoreCase("DC") ? "DC" : "AC",
              row.path("ambient_c").isNumber() ? row.path("ambient_c").asDouble() : null,
              parseDate(row.path("started_at").asText(null))));
    }
    return sessions;
  }

  private List<MlDtos.ServiceVisitIn> serviceVisits(JsonNode payload) {
    JsonNode rows = payload.isArray() ? payload : payload.path("visits");
    List<MlDtos.ServiceVisitIn> visits = new ArrayList<>();
    if (!rows.isArray()) {
      return visits;
    }
    for (JsonNode row : rows) {
      LocalDate visitedAt = parseDate(row.path("visited_at").asText(null));
      if (visitedAt == null || !row.path("soce_pct").isNumber()) {
        continue;
      }
      visits.add(
          new MlDtos.ServiceVisitIn(
              visitedAt, row.path("soce_pct").asDouble(), row.path("odometer_miles").asDouble(0)));
    }
    return visits;
  }

  private MlDtos.PartnerIn partner(JsonNode payload) {
    if (!payload.path("score_pct").isNumber()) {
      return null;
    }
    return new MlDtos.PartnerIn(
        payload.path("score_pct").asDouble(), payload.path("vendor").asText("partner"));
  }

  private boolean uploadedRecallOpen(List<Evidence> rows) {
    return rows.stream()
        .filter(row -> row.getType() == com.revolt.gateway.evidence.EvidenceType.RECALL)
        .anyMatch(row -> row.getPayload().path("open").asBoolean(false));
  }

  // ------------------------------------------------------------------ derivation

  /** The demo catalogue's stable slug, e.g. "Tesla Model 3" → "tesla-model-3". */
  static String modelKey(EvModel model) {
    return (model.getMake() + "-" + model.getModel())
        .toLowerCase(Locale.ROOT)
        .replaceAll("[^a-z0-9]+", "-")
        .replaceAll("(^-|-$)", "");
  }

  private static double ageYears(Vehicle vehicle, LocalDate asOf) {
    LocalDate start =
        vehicle.getPackReplacedOn() != null
            ? vehicle.getPackReplacedOn()
            : vehicle.getInServiceDate();
    long days = ChronoUnit.DAYS.between(start, asOf);
    return Math.max(days / DAYS_PER_YEAR, 0.0);
  }

  private double annualMiles(Vehicle vehicle, double ageYears) {
    double years = Math.max(ageYears, 0.25);
    double rate = vehicle.getOdometerMiles() / years;
    return Math.min(Math.max(rate, properties.annualMilesFloor()), properties.annualMilesCap());
  }

  private static double dcfcShare(List<MlDtos.ChargeSessionIn> sessions) {
    if (sessions.isEmpty()) {
      return 0.0;
    }
    long dc = sessions.stream().filter(session -> "DC".equals(session.chargerType())).count();
    return (double) dc / sessions.size();
  }

  private static double rateFromForecast(MlDtos.AppraisalResponse response) {
    List<MlDtos.ForecastPointOut> points = response.forecast().points();
    if (points.size() < 2) {
      return 0.0;
    }
    return points.get(1).mean() - points.get(0).mean();
  }

  private static LocalDate parseDate(String raw) {
    if (raw == null || raw.isBlank()) {
      return null;
    }
    try {
      return LocalDate.parse(raw.length() > 10 ? raw.substring(0, 10) : raw);
    } catch (RuntimeException ex) {
      return null;
    }
  }

  private static BigDecimal round(double value, int scale) {
    return BigDecimal.valueOf(value).setScale(scale, RoundingMode.HALF_UP);
  }
}
