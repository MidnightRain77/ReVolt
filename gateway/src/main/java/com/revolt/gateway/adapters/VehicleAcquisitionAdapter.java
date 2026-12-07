package com.revolt.gateway.adapters;

/** Vehicle Acquisition AI integration (CLAUDE.md §10). MOCK in this prototype. */
public interface VehicleAcquisitionAdapter {

  void send(AcquisitionLeadRequest lead);
}
