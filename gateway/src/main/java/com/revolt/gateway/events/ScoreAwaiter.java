package com.revolt.gateway.events;

import com.revolt.gateway.appraisal.AppraisalView;
import java.time.Duration;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import org.springframework.stereotype.Component;

/**
 * Lets a synchronous caller (the customer offer page) wait for the event-driven re-score it just
 * triggered without turning the event path back into an inline appraisal.
 */
@Component
public class ScoreAwaiter {

  private final Map<UUID, CompletableFuture<AppraisalView>> waiters = new ConcurrentHashMap<>();

  /** Completed results for callers that arrive after the (synchronous) re-score finished. */
  private final Map<UUID, AppraisalView> completed = new ConcurrentHashMap<>();

  public CompletableFuture<AppraisalView> expect(UUID correlationId) {
    return waiters.computeIfAbsent(correlationId, ignored -> new CompletableFuture<>());
  }

  public AppraisalView await(UUID correlationId, Duration timeout) {
    AppraisalView alreadyDone = completed.remove(correlationId);
    if (alreadyDone != null) {
      return alreadyDone;
    }
    CompletableFuture<AppraisalView> future = expect(correlationId);
    try {
      return future.get(timeout.toMillis(), TimeUnit.MILLISECONDS);
    } catch (Exception ex) {
      return null;
    } finally {
      waiters.remove(correlationId);
    }
  }

  public void complete(UUID correlationId, AppraisalView view) {
    completed.put(correlationId, view);
    if (completed.size() > 200) {
      completed.clear();
    }
    CompletableFuture<AppraisalView> future = waiters.get(correlationId);
    if (future != null) {
      future.complete(view);
    }
  }
}
