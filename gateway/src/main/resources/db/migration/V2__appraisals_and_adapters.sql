-- Phase 4 schema additions (CLAUDE.md §6, §7.6, §13).
--
--   * vehicle.lease_end_months — §7.6 Path B needs "near lease end" to raise an acquisition
--     signal. §9's simulator already produces it; §6's vehicle table omitted the column.
--   * appraisal.evidence_ids — §13 requires every appraisal to record which evidence it used.
--   * dms_repair_order — seeded repair orders behind the MOCK DMS adapter.
--   * acquisition_lead — leads delivered to the MOCK Vehicle Acquisition AI receiver, so the
--     integration can be inspected instead of vanishing into a webhook.

ALTER TABLE vehicle
    ADD COLUMN lease_end_months integer
        CHECK (lease_end_months IS NULL OR lease_end_months >= 0);

ALTER TABLE appraisal
    ADD COLUMN evidence_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
    -- The complete ml-service response, so /latest and the public offer render exactly what was
    -- scored (ladder and route reasons included) without re-deriving anything.
    ADD COLUMN payload jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE dms_repair_order (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vin              varchar(17)  NOT NULL,
    repair_order_no  varchar(32)  NOT NULL,
    opened_on        date         NOT NULL,
    odometer_miles   integer      NOT NULL CHECK (odometer_miles >= 0),
    ro_type          varchar(32)  NOT NULL,
    description      varchar(256) NOT NULL,
    -- A service-lane OBD read, when the repair order recorded one. Null for pure mechanical work.
    soce_pct         numeric(5, 2) CHECK (soce_pct IS NULL OR (soce_pct >= 0 AND soce_pct <= 100)),
    CONSTRAINT dms_repair_order_no_uq UNIQUE (vin, repair_order_no)
);

CREATE INDEX dms_repair_order_vin_opened_idx ON dms_repair_order (vin, opened_on DESC);

CREATE TABLE acquisition_lead (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vin          varchar(17) NOT NULL,
    appraisal_id uuid REFERENCES appraisal (id) ON DELETE SET NULL,
    payload      jsonb       NOT NULL,
    source       varchar(32) NOT NULL,
    received_at  timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX acquisition_lead_received_idx ON acquisition_lead (received_at DESC);
CREATE INDEX acquisition_lead_vin_idx ON acquisition_lead (vin);
