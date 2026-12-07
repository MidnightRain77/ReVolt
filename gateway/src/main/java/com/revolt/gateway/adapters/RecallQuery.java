package com.revolt.gateway.adapters;

/**
 * One recall lookup.
 *
 * @param synthetic true for the seeded demo fleet, which uses the pinned recall list so demo runs
 *     stay reproducible
 */
public record RecallQuery(
    String vin, String make, String model, int modelYear, boolean synthetic) {}
