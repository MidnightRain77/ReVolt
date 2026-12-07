package com.revolt.gateway.common;

import com.fasterxml.jackson.databind.JsonNode;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.TreeMap;

/**
 * Deterministic JSON serialization for HMAC signing (CLAUDE.md §13).
 *
 * <p>Object keys are sorted at every level, numbers are rendered as plain decimals with exactly
 * three fractional digits, and whitespace is omitted. Both the signer and the verifier pass their
 * tree through this function, so PostgreSQL's JSONB key reordering and numeric formatting cannot
 * change a valid signature — only a changed value can.
 */
public final class CanonicalJson {

  private static final int SCALE = 3;

  private CanonicalJson() {}

  /** Canonical text for a JSON tree. */
  public static String of(JsonNode node) {
    StringBuilder out = new StringBuilder();
    write(node, out);
    return out.toString();
  }

  private static void write(JsonNode node, StringBuilder out) {
    if (node == null || node.isNull()) {
      out.append("null");
    } else if (node.isNumber()) {
      writeNumber(node.decimalValue(), out);
    } else if (node.isBoolean()) {
      out.append(node.asBoolean());
    } else if (node.isTextual()) {
      writeString(node.asText(), out);
    } else if (node.isArray()) {
      out.append('[');
      for (int i = 0; i < node.size(); i++) {
        if (i > 0) {
          out.append(',');
        }
        write(node.get(i), out);
      }
      out.append(']');
    } else {
      TreeMap<String, JsonNode> sorted = new TreeMap<>();
      Iterator<String> names = node.fieldNames();
      while (names.hasNext()) {
        String name = names.next();
        sorted.put(name, node.get(name));
      }
      out.append('{');
      boolean first = true;
      for (var entry : sorted.entrySet()) {
        if (!first) {
          out.append(',');
        }
        first = false;
        writeString(entry.getKey(), out);
        out.append(':');
        write(entry.getValue(), out);
      }
      out.append('}');
    }
  }

  private static void writeNumber(BigDecimal value, StringBuilder out) {
    BigDecimal fixed = value.setScale(SCALE, RoundingMode.HALF_UP);
    if (fixed.signum() == 0) {
      out.append("0.000");
      return;
    }
    out.append(fixed.toPlainString());
  }

  private static void writeString(String value, StringBuilder out) {
    out.append('"');
    for (int i = 0; i < value.length(); i++) {
      char c = value.charAt(i);
      switch (c) {
        case '"' -> out.append("\\\"");
        case '\\' -> out.append("\\\\");
        case '\n' -> out.append("\\n");
        case '\r' -> out.append("\\r");
        case '\t' -> out.append("\\t");
        default -> {
          if (c < 0x20) {
            out.append(String.format("\\u%04x", (int) c));
          } else {
            out.append(c);
          }
        }
      }
    }
    out.append('"');
  }

  /** Sorted key list, for tests and for building a readable payload. */
  static List<String> keys(JsonNode node) {
    List<String> names = new ArrayList<>();
    node.fieldNames().forEachRemaining(names::add);
    names.sort(String::compareTo);
    return names;
  }
}
