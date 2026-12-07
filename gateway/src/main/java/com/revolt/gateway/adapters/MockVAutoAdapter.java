package com.revolt.gateway.adapters;

import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.ml.MlDtos;
import com.revolt.gateway.vehicle.EvModel;
import java.math.BigDecimal;
import java.math.RoundingMode;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

/**
 * MOCK vAuto adapter: delegates to the ml-service's {@code /v1/mock/vauto/book-value}, which prices
 * the CLAUDE.md §7.7 depreciation formula over MSRP and mileage.
 *
 * <p>Both the ml-service response and every surface that shows this value label it MOCK — this is
 * not a real vAuto valuation.
 */
@Component
@ConditionalOnProperty(name = "revolt.adapters.vauto", havingValue = "mock", matchIfMissing = true)
public class MockVAutoAdapter implements VAutoAdapter {

  private final MlClient mlClient;

  public MockVAutoAdapter(MlClient mlClient) {
    this.mlClient = mlClient;
  }

  @Override
  public BookValue bookValue(EvModel model, double ageYears, int odometerMiles) {
    MlDtos.BookValueResponse response =
        mlClient.bookValue(
            new MlDtos.BookValueRequest(
                model.getMsrpUsd().doubleValue(), Math.max(0, ageYears), odometerMiles));
    return new BookValue(
        BigDecimal.valueOf(response.vBookUsd()).setScale(2, RoundingMode.HALF_UP),
        response.mock(),
        response.note());
  }
}
