package com.revolt.gateway.evidence;

import com.fasterxml.jackson.databind.JsonNode;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.time.Instant;

/**
 * Body for a JSON evidence upload (OBD snapshot, partner score, service history or recall).
 *
 * <p>Charging sessions are not accepted here: they arrive as a CSV so the columns can be checked
 * row by row (CLAUDE.md §10 gateway). {@code payload} is stored verbatim as JSONB.
 */
public record EvidenceCreateRequest(
    @NotNull @Schema(examples = "OBD_SNAPSHOT") EvidenceType type,
    @NotNull JsonNode payload,
    @Size(max = 128) String sourceLabel,
    @Schema(description = "When the evidence was observed (ISO-8601); defaults to now.")
        Instant capturedAt) {}
