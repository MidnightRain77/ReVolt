package com.revolt.gateway.evidence;

import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.common.FieldErrorItem;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.springframework.stereotype.Component;

/**
 * Parses the charging-session CSV with exactly the columns of {@code data/demo/car2_charging.csv}:
 *
 * <pre>session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c</pre>
 *
 * <p>Every row is validated (SOC 0–100, {@code soc_end > soc_start}, {@code kwh_grid > 0}, {@code
 * charger_type ∈ {AC, DC}}) and all failures are collected before throwing, so the caller gets one
 * 400 listing each bad line instead of fixing them one at a time. {@code row} in an error is the
 * 1-based line number in the file (the header is line 1).
 */
@Component
public class ChargeSessionsCsvParser {

  static final List<String> COLUMNS =
      List.of(
          "session_id",
          "started_at",
          "soc_start",
          "soc_end",
          "kwh_grid",
          "charger_type",
          "ambient_c");
  private static final int MAX_ROWS = 5000;
  private static final BigDecimal HUNDRED = BigDecimal.valueOf(100);

  /**
   * @param content the uploaded bytes (UTF-8, optional BOM)
   * @return validated sessions in file order
   * @throws BadRequestException with one {@link FieldErrorItem} per bad row (or a header error)
   */
  public List<ChargeSessionRecord> parse(byte[] content) {
    String text = new String(content, StandardCharsets.UTF_8);
    if (text.startsWith("\uFEFF")) {
      text = text.substring(1);
    }

    List<String> lines = text.lines().toList();
    int headerLine = -1;
    for (int i = 0; i < lines.size(); i++) {
      if (!lines.get(i).isBlank()) {
        headerLine = i;
        break;
      }
    }
    if (headerLine < 0) {
      throw new BadRequestException(
          "CSV file is empty", List.of(new FieldErrorItem(1, "header", "no header row found")));
    }

    Map<String, Integer> index = readHeader(headerLine + 1, split(lines.get(headerLine)));
    List<ChargeSessionRecord> sessions = new ArrayList<>();
    List<FieldErrorItem> errors = new ArrayList<>();

    for (int i = headerLine + 1; i < lines.size(); i++) {
      String line = lines.get(i);
      if (line.isBlank()) {
        continue;
      }
      int lineNumber = i + 1;
      if (sessions.size() >= MAX_ROWS) {
        throw new BadRequestException(
            "CSV contains more than " + MAX_ROWS + " sessions",
            List.of(new FieldErrorItem(lineNumber, "file", "too many rows")));
      }
      List<String> cells = split(line);
      if (cells.size() != COLUMNS.size()) {
        errors.add(
            new FieldErrorItem(
                lineNumber,
                "row",
                "expected " + COLUMNS.size() + " columns but found " + cells.size()));
        continue;
      }
      ChargeSessionRecord record = parseRow(lineNumber, cells, index, errors);
      if (record != null) {
        sessions.add(record);
      }
    }

    if (!errors.isEmpty()) {
      throw new BadRequestException("Charging-session CSV has invalid rows", errors);
    }
    if (sessions.isEmpty()) {
      throw new BadRequestException(
          "CSV has a header but no data rows",
          List.of(new FieldErrorItem(headerLine + 1, "file", "no data rows")));
    }
    return sessions;
  }

  private Map<String, Integer> readHeader(int lineNumber, List<String> headerCells) {
    Map<String, Integer> index = new LinkedHashMap<>();
    List<FieldErrorItem> errors = new ArrayList<>();

    for (int i = 0; i < headerCells.size(); i++) {
      String name = headerCells.get(i).trim().toLowerCase(Locale.ROOT);
      if (name.isEmpty()) {
        errors.add(new FieldErrorItem(lineNumber, "header", "column " + (i + 1) + " is blank"));
      } else if (!COLUMNS.contains(name)) {
        errors.add(new FieldErrorItem(lineNumber, name, "unknown column"));
      } else if (index.containsKey(name)) {
        errors.add(new FieldErrorItem(lineNumber, name, "duplicate column"));
      } else {
        index.put(name, i);
      }
    }
    for (String required : COLUMNS) {
      if (!index.containsKey(required)
          && errors.stream().noneMatch(e -> required.equals(e.field()))) {
        errors.add(new FieldErrorItem(lineNumber, required, "missing column"));
      }
    }
    if (!errors.isEmpty()) {
      throw new BadRequestException("CSV header must be: " + String.join(",", COLUMNS), errors);
    }
    return index;
  }

  private ChargeSessionRecord parseRow(
      int lineNumber, List<String> cells, Map<String, Integer> index, List<FieldErrorItem> errors) {
    int errorsBefore = errors.size();

    String sessionId = cells.get(index.get("session_id")).trim();
    if (sessionId.isEmpty()) {
      errors.add(new FieldErrorItem(lineNumber, "session_id", "is required"));
    } else if (sessionId.length() > 64) {
      errors.add(new FieldErrorItem(lineNumber, "session_id", "must be at most 64 characters"));
    }

    LocalDate startedAt = parseDate(lineNumber, cells, index, "started_at", errors);
    BigDecimal socStart = parseDecimal(lineNumber, cells, index, "soc_start", errors);
    BigDecimal socEnd = parseDecimal(lineNumber, cells, index, "soc_end", errors);
    BigDecimal kwhGrid = parseDecimal(lineNumber, cells, index, "kwh_grid", errors);

    if (socStart != null && (socStart.signum() < 0 || socStart.compareTo(HUNDRED) > 0)) {
      errors.add(new FieldErrorItem(lineNumber, "soc_start", "must be between 0 and 100"));
    }
    if (socEnd != null && (socEnd.signum() < 0 || socEnd.compareTo(HUNDRED) > 0)) {
      errors.add(new FieldErrorItem(lineNumber, "soc_end", "must be between 0 and 100"));
    }
    if (socStart != null && socEnd != null && socEnd.compareTo(socStart) <= 0) {
      errors.add(new FieldErrorItem(lineNumber, "soc_end", "must be greater than soc_start"));
    }
    if (kwhGrid != null && kwhGrid.signum() <= 0) {
      errors.add(new FieldErrorItem(lineNumber, "kwh_grid", "must be greater than 0"));
    }

    String chargerType = cells.get(index.get("charger_type")).trim().toUpperCase(Locale.ROOT);
    if (!chargerType.equals("AC") && !chargerType.equals("DC")) {
      errors.add(new FieldErrorItem(lineNumber, "charger_type", "must be AC or DC"));
    }

    BigDecimal ambientC = null;
    String ambientRaw = cells.get(index.get("ambient_c")).trim();
    if (!ambientRaw.isEmpty()) {
      ambientC = parseDecimal(lineNumber, cells, index, "ambient_c", errors);
      if (ambientC != null
          && (ambientC.compareTo(BigDecimal.valueOf(-60)) < 0
              || ambientC.compareTo(BigDecimal.valueOf(80)) > 0)) {
        errors.add(new FieldErrorItem(lineNumber, "ambient_c", "must be between -60 and 80 °C"));
      }
    }

    if (errors.size() > errorsBefore) {
      return null;
    }
    return new ChargeSessionRecord(
        sessionId, startedAt, socStart, socEnd, kwhGrid, chargerType, ambientC);
  }

  private LocalDate parseDate(
      int lineNumber,
      List<String> cells,
      Map<String, Integer> index,
      String column,
      List<FieldErrorItem> errors) {
    String raw = cells.get(index.get(column)).trim();
    if (raw.isEmpty()) {
      errors.add(new FieldErrorItem(lineNumber, column, "is required (YYYY-MM-DD)"));
      return null;
    }
    try {
      return LocalDate.parse(raw);
    } catch (DateTimeParseException ex) {
      errors.add(new FieldErrorItem(lineNumber, column, "must be an ISO date (YYYY-MM-DD)"));
      return null;
    }
  }

  private BigDecimal parseDecimal(
      int lineNumber,
      List<String> cells,
      Map<String, Integer> index,
      String column,
      List<FieldErrorItem> errors) {
    String raw = cells.get(index.get(column)).trim();
    if (raw.isEmpty()) {
      errors.add(new FieldErrorItem(lineNumber, column, "is required"));
      return null;
    }
    try {
      return new BigDecimal(raw);
    } catch (NumberFormatException ex) {
      errors.add(new FieldErrorItem(lineNumber, column, "must be a number"));
      return null;
    }
  }

  /** Splits one line, supporting double-quoted fields with {@code ""} escapes. */
  private static List<String> split(String line) {
    List<String> cells = new ArrayList<>();
    StringBuilder current = new StringBuilder();
    boolean quoted = false;
    for (int i = 0; i < line.length(); i++) {
      char c = line.charAt(i);
      if (quoted) {
        if (c == '"') {
          if (i + 1 < line.length() && line.charAt(i + 1) == '"') {
            current.append('"');
            i++;
          } else {
            quoted = false;
          }
        } else {
          current.append(c);
        }
      } else if (c == '"') {
        quoted = true;
      } else if (c == ',') {
        cells.add(current.toString().trim());
        current.setLength(0);
      } else {
        current.append(c);
      }
    }
    cells.add(current.toString().trim());
    return cells;
  }
}
