package com.revolt.gateway.adapters;

import com.revolt.gateway.vehicle.EvModel;

/** vAuto integration (CLAUDE.md §10). MOCK in this prototype; the real feed is fail-closed. */
public interface VAutoAdapter {

  /**
   * @param model catalogue row supplying MSRP
   * @param ageYears age in years at the appraisal date
   * @param odometerMiles current odometer
   */
  BookValue bookValue(EvModel model, double ageYears, int odometerMiles);
}
