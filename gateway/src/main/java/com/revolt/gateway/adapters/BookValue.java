package com.revolt.gateway.adapters;

import java.math.BigDecimal;

/**
 * A mock vAuto book value (CLAUDE.md §7.7, §10).
 *
 * @param mock always {@code true} in this prototype; shown as a MOCK label wherever it appears
 * @param note provenance text from the adapter
 */
public record BookValue(BigDecimal vBookUsd, boolean mock, String note) {}
