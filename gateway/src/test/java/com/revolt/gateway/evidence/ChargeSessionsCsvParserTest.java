package com.revolt.gateway.evidence;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.revolt.gateway.common.BadRequestException;
import com.revolt.gateway.common.FieldErrorItem;
import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.ClassPathResource;

/** CSV contract for {@code data/demo/car2_charging.csv} (CLAUDE.md §10 gateway). */
class ChargeSessionsCsvParserTest {

  private final ChargeSessionsCsvParser parser = new ChargeSessionsCsvParser();

  @Test
  void parsesTheDemoCustomerFile() throws IOException {
    byte[] bytes = new ClassPathResource("car2_charging.csv").getInputStream().readAllBytes();

    List<ChargeSessionRecord> sessions = parser.parse(bytes);

    assertThat(sessions).hasSize(12);
    ChargeSessionRecord first = sessions.get(0);
    assertThat(first.sessionId()).isEqualTo("car2-s01");
    assertThat(first.startedAt()).isEqualTo(LocalDate.of(2025, 5, 4));
    assertThat(first.socStart()).isEqualByComparingTo(new BigDecimal("32.0"));
    assertThat(first.socEnd()).isEqualByComparingTo(new BigDecimal("73.8"));
    assertThat(first.deltaSocPct()).isEqualByComparingTo(new BigDecimal("41.8"));
    assertThat(first.chargerType()).isEqualTo("DC");
    assertThat(first.ambientC()).isEqualByComparingTo(new BigDecimal("21.5"));
  }

  @Test
  void reportsEveryBadRowWithItsFileLineAndColumn() {
    String csv =
        "session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c\n"
            + "s1,2025-01-01,60.0,40.0,20.0,AC,20.0\n"
            + "s2,2025-01-02,10.0,50.0,-5.0,XYZ,\n";

    assertThatThrownBy(() -> parser.parse(csv.getBytes(StandardCharsets.UTF_8)))
        .isInstanceOf(BadRequestException.class)
        .satisfies(
            ex -> {
              List<FieldErrorItem> errors = ((BadRequestException) ex).errors();
              assertThat(errors)
                  .anyMatch(e -> e.row() == 2 && e.field().equals("soc_end"))
                  .anyMatch(e -> e.row() == 3 && e.field().equals("kwh_grid"))
                  .anyMatch(e -> e.row() == 3 && e.field().equals("charger_type"));
              assertThat(errors).hasSize(3);
            });
  }

  @Test
  void rejectsAnUnknownOrMissingHeaderColumn() {
    String csv = "session_id,soc_start,soc_end\ns1,10,80\n";

    assertThatThrownBy(() -> parser.parse(csv.getBytes(StandardCharsets.UTF_8)))
        .isInstanceOf(BadRequestException.class)
        .satisfies(
            ex ->
                assertThat(((BadRequestException) ex).errors())
                    .anyMatch(e -> e.field().equals("started_at"))
                    .anyMatch(e -> e.field().equals("kwh_grid"))
                    .anyMatch(e -> e.field().equals("charger_type")));
  }

  @Test
  void rejectsABadDateAndANonNumericSoc() {
    String csv =
        "session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c\n"
            + "s1,04/05/2025,ten,80.0,20.0,AC,20.0\n";

    assertThatThrownBy(() -> parser.parse(csv.getBytes(StandardCharsets.UTF_8)))
        .isInstanceOf(BadRequestException.class)
        .satisfies(
            ex -> {
              List<FieldErrorItem> errors = ((BadRequestException) ex).errors();
              assertThat(errors)
                  .anyMatch(e -> e.field().equals("started_at"))
                  .anyMatch(e -> e.field().equals("soc_start"));
            });
  }

  @Test
  void rejectsAHeaderWithNoDataRows() {
    String csv = "session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c\n";

    assertThatThrownBy(() -> parser.parse(csv.getBytes(StandardCharsets.UTF_8)))
        .isInstanceOf(BadRequestException.class)
        .hasMessageContaining("no data rows");
  }

  @Test
  void rejectsAnEmptyFile() {
    assertThatThrownBy(() -> parser.parse(new byte[0]))
        .isInstanceOf(BadRequestException.class)
        .hasMessageContaining("empty");
  }
}
