package com.revolt.gateway.support;

import static com.github.tomakehurst.wiremock.client.WireMock.aResponse;
import static com.github.tomakehurst.wiremock.client.WireMock.post;
import static com.github.tomakehurst.wiremock.client.WireMock.urlEqualTo;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.github.tomakehurst.wiremock.WireMockServer;
import java.time.LocalDate;

/** Canned ml-service responses: the contract in {@code MlDtos}, as JSON. */
public final class MlStubs {

  private static final ObjectMapper MAPPER = new ObjectMapper();

  private MlStubs() {}

  /** A complete {@code /v1/appraise} response with a chosen route, SoH and alert set. */
  public static String appraisal(
      String vin, String route, double soh, double sigma, double offer, String... alertKinds) {
    double lcb = soh - 1.645 * sigma;
    ObjectNode root = MAPPER.createObjectNode();
    root.put("vin", vin);
    root.put("as_of", LocalDate.now().toString());

    ObjectNode fusion = root.putObject("fusion");
    fusion.put("soh_mean", soh);
    fusion.put("sigma", sigma);
    fusion.put("lcb", lcb);
    fusion.putObject("ci90").put("low", lcb).put("high", soh + 1.645 * sigma);
    fusion.putArray("contributions");
    ArrayNode flags = fusion.putArray("flags");
    ArrayNode tiers = fusion.putArray("tiers_present");
    tiers.add("A").add("B");

    root.putArray("flags");
    root.putArray("shap_top");
    root.put("soh_c", soh);
    root.put("sigma_c", sigma);

    ObjectNode forecast = root.putObject("forecast");
    ArrayNode points = forecast.putArray("points");
    points.addObject().put("t_years", 0).put("mean", soh).put("sigma", sigma);
    points.addObject().put("t_years", 1).put("mean", soh - 1.8).put("sigma", sigma + 0.3);
    forecast.put("t_end_years", 5.0);
    forecast.put("p_below_floor", 0.02);

    ObjectNode warranty = root.putObject("warranty");
    warranty.put("years", 8);
    warranty.put("miles", 120000);
    warranty.put("soh_floor_pct", 70.0);
    warranty.put("ends_on", LocalDate.now().plusYears(5).toString());
    warranty.put("as_of", LocalDate.now().toString());
    warranty.put("years_remaining", 5.0);
    warranty.put("miles_remaining", 91550.0);
    root.put("p_below_floor", 0.02);

    ObjectNode price = root.putObject("offer");
    price.put("v_book_usd", 20000.0);
    price.put("battery_adj_usd", 336.0);
    price.put("reserve_usd", 0.0);
    price.put("offer_usd", offer);
    price.put("k_usd_per_soh_pt", 120.0);
    price.put("k_source", "fit");
    price.put("soh_ref", 92.0);
    price.put("lcb", lcb);
    price.put("p_below_floor", 0.02);
    price.put("coverage", 1.0);

    ObjectNode ladder = root.putObject("ladder");
    ladder.putArray("steps");
    ladder.put("evidence_bonus_usd", 0.0);
    ladder.put("next_evidence", "charging");
    ladder.put("next_achievable_bonus_usd", 150.0);

    ObjectNode routeNode = root.putObject("route");
    routeNode.put("route", route);
    routeNode.putArray("reasons").add("test reason");

    ArrayNode alerts = root.putArray("alerts");
    for (String kind : alertKinds) {
      alerts.addObject().put("kind", kind).put("message", "test alert").put("value", 1.0);
    }

    root.put("model_version", "rv-test");
    root.put("config_hash", "0123456789abcdef");
    flags.add("LOW_EVIDENCE");
    return root.toString();
  }

  /** Stubs the three calls one appraisal makes. */
  public static void stubAppraisal(WireMockServer server, String appraisalJson, double bookValue) {
    server.stubFor(
        post(urlEqualTo("/v1/appraise"))
            .willReturn(
                aResponse()
                    .withStatus(200)
                    .withHeader("Content-Type", "application/json")
                    .withBody(appraisalJson)));
    server.stubFor(
        post(urlEqualTo("/v1/mock/vauto/book-value"))
            .willReturn(
                aResponse()
                    .withStatus(200)
                    .withHeader("Content-Type", "application/json")
                    .withBody(
                        "{\"v_book_usd\":%s,\"mock\":true,\"note\":\"MOCK vAuto\"}"
                            .formatted(bookValue))));
    server.stubFor(
        com.github.tomakehurst.wiremock.client.WireMock.get(urlEqualTo("/v1/reference/cohort"))
            .willReturn(
                aResponse()
                    .withStatus(200)
                    .withHeader("Content-Type", "application/json")
                    .withBody(
                        """
                        {"model_version":"rv-test","k_usd_per_soh_pt":120.0,"cells":[
                          {"model":"tesla-model-3","age_year":3,"soh_ref":92.0,
                           "n_vehicles":100,"source":"cohort"}]}
                        """)));
    server.stubFor(
        post(urlEqualTo("/api/mock/vehicle-acquisition/leads"))
            .willReturn(aResponse().withStatus(201)));
  }
}
