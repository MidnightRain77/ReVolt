package com.revolt.gateway.ml;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;
import java.time.LocalDate;
import java.util.List;

/**
 * The ml-service contract (CLAUDE.md §10), transcribed from {@code ml-service/app/schemas.py}.
 *
 * <p>The service speaks {@code snake_case}; every record is annotated with {@link
 * SnakeCaseStrategy} so the gateway's own Java naming stays idiomatic. Nested records are grouped
 * here rather than in forty files — they exist only to carry the wire format.
 *
 * <p>Requests must be built with every required field set: the service rejects unknown fields and
 * missing required ones with a 422. Nulls are omitted by the gateway's Jackson configuration, which
 * is what {@code null} means here for optional fields.
 */
public final class MlDtos {

  private MlDtos() {}

  // ------------------------------------------------------------------ request

  @JsonNaming(SnakeCaseStrategy.class)
  public record AppraisalRequest(
      LocalDate asOf,
      VehicleIn vehicle,
      SpecIn spec,
      EvidenceIn evidence,
      Double vBookUsd,
      Double sohRef) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record VehicleIn(
      String vin,
      int modelYear,
      double odometerMiles,
      String climateZone,
      LocalDate inServiceDate,
      LocalDate packReplacedOn,
      @JsonProperty("is_synthetic") boolean isSynthetic) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record SpecIn(
      String evModelId,
      String chemistry,
      double usableKwh,
      double msrpUsd,
      double packReplacementCostUsd,
      double annualMiles,
      double dcfcShare,
      double avgParkedSoc,
      Integer leaseEndMonths,
      boolean recallOpen,
      WarrantyIn warranty) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record WarrantyIn(int years, double miles, double sohFloorPct, LocalDate endsOn) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record EvidenceIn(
      ObdIn obd,
      List<ChargeSessionIn> chargeSessions,
      List<ServiceVisitIn> serviceVisits,
      PartnerIn partner) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ObdIn(double socePct, List<Double> cellVoltagesV, Double packTempC) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ChargeSessionIn(
      double deltaSocPct,
      double kwhGrid,
      String chargerType,
      Double ambientC,
      LocalDate startedAt) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ServiceVisitIn(LocalDate visitedAt, double socePct, double odometerMiles) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record PartnerIn(double scorePct, String vendor) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record BookValueRequest(double msrpUsd, double ageYears, double odometerMiles) {}

  // ----------------------------------------------------------------- response

  @JsonNaming(SnakeCaseStrategy.class)
  public record BookValueResponse(double vBookUsd, boolean mock, String note) {}

  /** {@code POST /v1/explain}: one computed appraisal, one audience. */
  public record ExplainRequest(
      @JsonProperty("appraisal_json") com.fasterxml.jackson.databind.JsonNode appraisalJson,
      String audience) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ExplainResponse(
      String text,
      String provider,
      String model,
      String audience,
      boolean guardrailTriggered,
      boolean cached,
      String promptVersion) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record CohortResponse(
      String modelVersion, double kUsdPerSohPt, List<CohortCellOut> cells) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record CohortCellOut(
      String model, int ageYear, double sohRef, int nVehicles, String source) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record AppraisalResponse(
      String vin,
      LocalDate asOf,
      FusionOut fusion,
      List<String> flags,
      List<ShapOut> shapTop,
      double sohC,
      double sigmaC,
      ForecastOut forecast,
      WarrantyOut warranty,
      double pBelowFloor,
      OfferOut offer,
      LadderOut ladder,
      RouteOut route,
      List<AlertOut> alerts,
      String modelVersion,
      String configHash) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record FusionOut(
      double sohMean,
      double sigma,
      double lcb,
      Ci90Out ci90,
      List<ContributionOut> contributions,
      List<String> flags,
      List<String> tiersPresent) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record Ci90Out(double low, double high) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ContributionOut(
      String name, String tier, double soh, double sigma, double weight, double precision) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ShapOut(String feature, double value, double contribution) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ForecastOut(List<ForecastPointOut> points, double tEndYears, double pBelowFloor) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record ForecastPointOut(double tYears, double mean, double sigma) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record WarrantyOut(
      int years,
      double miles,
      double sohFloorPct,
      LocalDate endsOn,
      LocalDate asOf,
      double yearsRemaining,
      double milesRemaining) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record OfferOut(
      double vBookUsd,
      double batteryAdjUsd,
      double reserveUsd,
      double offerUsd,
      double kUsdPerSohPt,
      String kSource,
      double sohRef,
      double lcb,
      double pBelowFloor,
      double coverage) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record LadderOut(
      List<LadderStepOut> steps,
      double evidenceBonusUsd,
      String nextEvidence,
      Double nextAchievableBonusUsd) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record LadderStepOut(
      String name, String label, boolean available, OfferOut offer, Double bonusUsd) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record RouteOut(String route, List<String> reasons) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record AlertOut(String kind, String message, Double value) {}

  /** {@code POST /v1/sim/next-obd}: the next plausible reading for a demo service visit. */
  @JsonNaming(SnakeCaseStrategy.class)
  public record SimNextObdRequest(
      double tYears, double soh, double rate, double sigma, double horizonYears) {}

  @JsonNaming(SnakeCaseStrategy.class)
  public record SimNextObdResponse(double socePct, double sigma, double tYears) {}
}
