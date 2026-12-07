-- The exact ml-service request behind each appraisal (CLAUDE.md §13 audit, §15 copilot).
--
-- Storing the request alongside the response makes an appraisal replayable: the copilot's
-- what-if tool re-runs the real pipeline on these inputs, and an auditor can see precisely which
-- evidence, warranty terms and book value produced a stored number.

ALTER TABLE appraisal
    ADD COLUMN request jsonb,
    -- §15 audit: the explanation and whether the numeric guardrail rejected a model answer.
    ADD COLUMN explanation_guardrail_triggered boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN appraisal.request IS
    'Verbatim /v1/appraise request: vehicle, spec, evidence, as_of, book value and cohort SoH_ref.';
