-- A 90% confidence interval is a statistical bound and may exceed the physical SoH range.
--
-- A car near end of life can legitimately have CI90 = [95.2, 101.8] (the upper bound is not a
-- claim that the pack is better than new), and a heavily degraded pack can have a lower bound
-- below zero. The mean stays inside [0, 100]; the interval endpoints do not have to. The ordering
-- constraint (ci_low <= soh_mean <= ci_high) still holds.

ALTER TABLE appraisal DROP CONSTRAINT IF EXISTS appraisal_ci_low_check;
ALTER TABLE appraisal DROP CONSTRAINT IF EXISTS appraisal_ci_high_check;
