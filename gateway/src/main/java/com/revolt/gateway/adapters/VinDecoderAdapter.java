package com.revolt.gateway.adapters;

import java.util.Optional;

/**
 * VIN decode (CLAUDE.md §10). The real implementation is NHTSA vPIC; the offline implementation
 * answers from the local catalogue. MOCK where the catalogue answers.
 */
public interface VinDecoderAdapter {

  Optional<DecodedVin> decode(String vin);
}
