package com.revolt.gateway.reference;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.revolt.gateway.adapters.ReferenceCache;
import com.revolt.gateway.ml.MlClient;
import com.revolt.gateway.ml.MlDtos;
import java.util.List;
import org.springframework.stereotype.Service;

/**
 * The §7.7 cohort {@code SoH_ref}: the median SoH for this model and age.
 *
 * <p>The table ships inside the ml-service's model bundle, so the gateway asks for it once and
 * caches the JSON in Redis for 24 h (CLAUDE.md §13). It is fetched lazily, on the first appraisal,
 * because the gateway may boot before the compute service is ready; a miss while the ml-service is
 * down surfaces as the usual 503 rather than a stale number.
 */
@Service
public class CohortService {

  private static final String CACHE_KEY = "v1:cohort";

  private final ReferenceCache cache;
  private final MlClient mlClient;
  private final ObjectMapper objectMapper;

  public CohortService(ReferenceCache cache, MlClient mlClient, ObjectMapper objectMapper) {
    this.cache = cache;
    this.mlClient = mlClient;
    this.objectMapper = objectMapper;
  }

  /**
   * Cohort median SoH for {@code model} at the completed year of age, falling back to that model's
   * median row and then to the prior when the model is unknown to the bundle.
   */
  public double sohRef(String model, double ageYears) {
    List<MlDtos.CohortCellOut> cells = cells();
    int ageYear = (int) Math.floor(Math.max(0, ageYears));
    Double cell = null;
    Double modelMedian = null;
    for (MlDtos.CohortCellOut row : cells) {
      if (!row.model().equals(model)) {
        continue;
      }
      if (row.ageYear() == ageYear) {
        cell = row.sohRef();
      }
      if ("model_fallback".equals(row.source())) {
        modelMedian = row.sohRef();
      }
    }
    if (cell != null) {
      return cell;
    }
    if (modelMedian != null) {
      return modelMedian;
    }
    return 100.0 - 1.5 * Math.max(0, ageYears);
  }

  private List<MlDtos.CohortCellOut> cells() {
    String json =
        cache.cohort(
            CACHE_KEY,
            () -> {
              try {
                return objectMapper.writeValueAsString(mlClient.cohort());
              } catch (JsonProcessingException ex) {
                throw new IllegalStateException("could not serialise the cohort table", ex);
              }
            });
    try {
      return objectMapper.readValue(json, MlDtos.CohortResponse.class).cells();
    } catch (JsonProcessingException ex) {
      throw new IllegalStateException("could not parse the cached cohort table", ex);
    }
  }
}
