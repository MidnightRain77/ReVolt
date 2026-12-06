package com.revolt.gateway.vehicle;

import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.common.ConflictException;
import com.revolt.gateway.common.NotFoundException;
import com.revolt.gateway.common.Vins;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Vehicle registration and lookup (CLAUDE.md §10 gateway). */
@Service
public class VehicleService {

  private final VehicleRepository vehicles;
  private final EvModelRepository evModels;
  private final AuditService auditService;

  public VehicleService(
      VehicleRepository vehicles, EvModelRepository evModels, AuditService auditService) {
    this.vehicles = vehicles;
    this.evModels = evModels;
    this.auditService = auditService;
  }

  @Transactional(readOnly = true)
  public List<VehicleResponse> list() {
    return vehicles.findAllByOrderByVinAsc().stream().map(VehicleResponse::from).toList();
  }

  @Transactional(readOnly = true)
  public VehicleResponse get(String vin) {
    return VehicleResponse.from(requireVehicle(vin));
  }

  @Transactional
  public VehicleResponse create(VehicleCreateRequest request, String actor) {
    String vin = request.vin();
    if (vehicles.existsByVin(vin)) {
      throw new ConflictException("Vehicle " + vin + " already exists");
    }
    if (request.packReplacedOn() != null
        && request.packReplacedOn().isBefore(request.inServiceDate())) {
      throw new BadRequestException("packReplacedOn cannot precede inServiceDate");
    }

    Vehicle vehicle = new Vehicle();
    vehicle.setVin(vin);
    vehicle.setModelYear(request.modelYear());
    vehicle.setOdometerMiles(request.odometerMiles());
    vehicle.setClimateZone(request.climateZone());
    vehicle.setInServiceDate(request.inServiceDate());
    vehicle.setPackReplacedOn(request.packReplacedOn());
    vehicle.setSynthetic(Boolean.TRUE.equals(request.synthetic()));
    vehicle.setEvModel(resolveEvModel(request));
    vehicles.save(vehicle);

    auditService.record(
        actor,
        AuditAction.VEHICLE_CREATE,
        "VEHICLE",
        vehicle.getId().toString(),
        Map.of("vin", vin, "isSynthetic", vehicle.isSynthetic()));

    return VehicleResponse.from(vehicle);
  }

  /** Loads a vehicle by VIN, normalizing case so lookups never depend on how the VIN was typed. */
  @Transactional(readOnly = true)
  public Vehicle requireVehicle(String vin) {
    return vehicles
        .findByVin(Vins.normalize(vin))
        .orElseThrow(() -> new NotFoundException("No vehicle with VIN " + Vins.normalize(vin)));
  }

  private EvModel resolveEvModel(VehicleCreateRequest request) {
    if (request.evModelId() != null) {
      return evModels
          .findById(request.evModelId())
          .orElseThrow(() -> new NotFoundException("No EV model with id " + request.evModelId()));
    }
    if (request.evModel() == null) {
      return null;
    }
    EvModelRequest spec = request.evModel();
    int yearFrom = spec.yearFrom() == null ? request.modelYear() : spec.yearFrom();
    return evModels
        .findByMakeIgnoreCaseAndModelIgnoreCaseAndYearFrom(spec.make(), spec.model(), yearFrom)
        .orElseGet(() -> evModels.save(newEvModel(spec, yearFrom)));
  }

  private EvModel newEvModel(EvModelRequest spec, int yearFrom) {
    EvModel model = new EvModel();
    model.setMake(spec.make().trim());
    model.setModel(spec.model().trim());
    model.setYearFrom(yearFrom);
    model.setYearTo(spec.yearTo());
    model.setUsableKwh(spec.usableKwh());
    model.setChemistry(spec.chemistry());
    model.setWarrantyYears(spec.warrantyYears());
    model.setWarrantyMiles(spec.warrantyMiles());
    model.setWarrantySohFloorPct(spec.warrantySohFloorPct());
    model.setMsrpUsd(spec.msrpUsd());
    model.setPackReplacementCostUsd(spec.packReplacementCostUsd());
    model.setSource(spec.source());
    return model;
  }
}
