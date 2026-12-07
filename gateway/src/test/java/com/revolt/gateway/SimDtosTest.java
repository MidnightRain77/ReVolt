package com.revolt.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.ml.MlDtos;
import org.junit.jupiter.api.Test;

/** The ml-service simulator speaks snake_case; a rename here breaks the service visit silently. */
class SimDtosTest {

  private final ObjectMapper mapper = new ObjectMapper();

  @Test
  void simRequestAndResponseUseSnakeCase() throws Exception {
    JsonNode request = mapper.valueToTree(new MlDtos.SimNextObdRequest(3.5, 84.0, -1.9, 0.7, 0.5));
    assertThat(request.path("t_years").asDouble()).isEqualTo(3.5);
    assertThat(request.path("horizon_years").asDouble()).isEqualTo(0.5);
    assertThat(request.has("tYears")).isFalse();

    JsonNode response =
        mapper.readTree("{\"soce_pct\":83.1,\"sigma\":0.8,\"t_years\":4.0}").deepCopy();
    MlDtos.SimNextObdResponse parsed =
        mapper.convertValue(response, MlDtos.SimNextObdResponse.class);
    assertThat(parsed.socePct()).isEqualTo(83.1);
    assertThat(parsed.tYears()).isEqualTo(4.0);
  }
}
