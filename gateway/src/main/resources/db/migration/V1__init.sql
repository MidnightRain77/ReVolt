-- ReVolt gateway schema, version 1 (CLAUDE.md §6).
--
-- One table per entity in the specification, with the checks that keep bad synthetic data out:
--   * vehicle.vin is unique and always 17 characters;
--   * evidence tier/type and appraisal route are closed enumerations;
--   * JSONB payloads carry the raw evidence, flags, contributions, forecast, offer and certificate
--     content, so a later scoring pass can be replayed from what was actually stored;
--   * indexes match the read paths (per-vehicle evidence timeline, latest appraisal, alert inbox).
--
-- The user table is named app_user: `user` is a reserved word in PostgreSQL, and quoting an
-- identifier everywhere is a maintenance trap.

CREATE TABLE ev_model (
    id                        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    make                      varchar(64)  NOT NULL,
    model                     varchar(64)  NOT NULL,
    year_from                 integer      NOT NULL CHECK (year_from BETWEEN 1990 AND 2100),
    year_to                   integer      CHECK (year_to IS NULL OR year_to >= year_from),
    usable_kwh                numeric(6, 2) NOT NULL CHECK (usable_kwh > 0),
    chemistry                 varchar(8)   NOT NULL CHECK (chemistry IN ('NMC', 'LFP')),
    warranty_years            integer      NOT NULL CHECK (warranty_years > 0),
    warranty_miles            integer      NOT NULL CHECK (warranty_miles > 0),
    warranty_soh_floor_pct    numeric(4, 1) NOT NULL CHECK (warranty_soh_floor_pct BETWEEN 0 AND 100),
    msrp_usd                  numeric(10, 2) NOT NULL CHECK (msrp_usd > 0),
    pack_replacement_cost_usd numeric(10, 2) NOT NULL CHECK (pack_replacement_cost_usd >= 0),
    source                    varchar(256) NOT NULL,
    CONSTRAINT ev_model_identity_uq UNIQUE (make, model, year_from)
);

CREATE TABLE vehicle (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vin             varchar(17) NOT NULL,
    ev_model_id     uuid REFERENCES ev_model (id) ON DELETE SET NULL,
    model_year      integer      NOT NULL CHECK (model_year BETWEEN 1990 AND 2100),
    odometer_miles  integer      NOT NULL CHECK (odometer_miles >= 0),
    climate_zone    varchar(8)   NOT NULL CHECK (climate_zone IN ('MILD', 'HOT', 'COLD')),
    in_service_date date         NOT NULL,
    pack_replaced_on date,
    is_synthetic    boolean      NOT NULL DEFAULT false,
    CONSTRAINT vehicle_vin_uq UNIQUE (vin),
    CONSTRAINT vehicle_vin_length_chk CHECK (char_length(vin) = 17),
    CONSTRAINT vehicle_pack_replaced_after_service_chk
        CHECK (pack_replaced_on IS NULL OR pack_replaced_on >= in_service_date)
);

CREATE INDEX vehicle_ev_model_idx ON vehicle (ev_model_id);

CREATE TABLE evidence (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id   uuid         NOT NULL REFERENCES vehicle (id) ON DELETE CASCADE,
    tier         varchar(1)   NOT NULL CHECK (tier IN ('A', 'B', 'C', 'D')),
    type         varchar(24)  NOT NULL
        CHECK (type IN ('OBD_SNAPSHOT', 'CHARGE_SESSIONS', 'SERVICE_HISTORY', 'PARTNER_SCORE', 'RECALL')),
    payload      jsonb        NOT NULL,
    source_label varchar(128) NOT NULL,
    captured_at  timestamp with time zone NOT NULL,
    created_by   varchar(320) NOT NULL
);

CREATE INDEX evidence_vehicle_captured_idx ON evidence (vehicle_id, captured_at DESC);

CREATE TABLE appraisal (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id       uuid          NOT NULL REFERENCES vehicle (id) ON DELETE CASCADE,
    created_at       timestamp with time zone NOT NULL DEFAULT now(),
    created_by       varchar(320)  NOT NULL,
    model_version    varchar(64)   NOT NULL,
    config_hash      varchar(64),
    soh_mean         numeric(6, 3) NOT NULL CHECK (soh_mean BETWEEN 0 AND 100),
    soh_sigma        numeric(6, 4) NOT NULL CHECK (soh_sigma > 0),
    ci_low           numeric(6, 3) NOT NULL CHECK (ci_low BETWEEN 0 AND 100),
    ci_high          numeric(6, 3) NOT NULL CHECK (ci_high BETWEEN 0 AND 100),
    flags            jsonb         NOT NULL DEFAULT '[]'::jsonb,
    contributions    jsonb         NOT NULL DEFAULT '[]'::jsonb,
    forecast         jsonb         NOT NULL DEFAULT '{}'::jsonb,
    offer            jsonb         NOT NULL DEFAULT '{}'::jsonb,
    route            varchar(16)   CHECK (route IN ('CPO', 'RETAIL', 'WHOLESALE', 'SECOND_LIFE')),
    explanation_text varchar(4000),
    CONSTRAINT appraisal_ci_order_chk CHECK (ci_low <= soh_mean AND soh_mean <= ci_high)
);

CREATE INDEX appraisal_vehicle_created_idx ON appraisal (vehicle_id, created_at DESC);

CREATE TABLE timeline_state (
    vehicle_id uuid PRIMARY KEY REFERENCES vehicle (id) ON DELETE CASCADE,
    t          numeric(10, 4) NOT NULL,
    soh        numeric(6, 3)  NOT NULL,
    rate       numeric(6, 3)  NOT NULL,
    cov        jsonb          NOT NULL DEFAULT '[]'::jsonb,
    updated_at timestamp with time zone NOT NULL DEFAULT now()
);

CREATE TABLE alert (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id uuid        NOT NULL REFERENCES vehicle (id) ON DELETE CASCADE,
    type       varchar(24) NOT NULL
        CHECK (type IN ('WARRANTY_WINDOW', 'ACQUISITION_SIGNAL', 'AGEING_OUTLIER', 'CONFLICT_REVIEW')),
    payload    jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status     varchar(16) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'DISMISSED')),
    created_at timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX alert_vehicle_created_idx ON alert (vehicle_id, created_at DESC);
CREATE INDEX alert_status_created_idx ON alert (status, created_at DESC);

CREATE TABLE certificate (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id  uuid        NOT NULL REFERENCES vehicle (id) ON DELETE CASCADE,
    appraisal_id uuid       NOT NULL REFERENCES appraisal (id) ON DELETE CASCADE,
    issued_at   timestamp with time zone NOT NULL DEFAULT now(),
    payload     jsonb       NOT NULL,
    signature   varchar(64) NOT NULL,
    revoked     boolean     NOT NULL DEFAULT false,
    CONSTRAINT certificate_appraisal_uq UNIQUE (appraisal_id)
);

CREATE INDEX certificate_vehicle_idx ON certificate (vehicle_id);

CREATE TABLE customer_link (
    token_hash   varchar(64) PRIMARY KEY,
    appraisal_id uuid        NOT NULL REFERENCES appraisal (id) ON DELETE CASCADE,
    expires_at   timestamp with time zone NOT NULL,
    created_at   timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX customer_link_appraisal_idx ON customer_link (appraisal_id);

CREATE TABLE audit_log (
    id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor     varchar(320) NOT NULL,
    action    varchar(48)  NOT NULL,
    entity    varchar(48)  NOT NULL,
    entity_id varchar(64),
    at        timestamp with time zone NOT NULL DEFAULT now(),
    details   jsonb        NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX audit_log_at_idx ON audit_log (at DESC);
CREATE INDEX audit_log_entity_idx ON audit_log (entity, entity_id);

CREATE TABLE app_user (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         varchar(320) NOT NULL,
    password_hash varchar(100) NOT NULL,
    role          varchar(16)  NOT NULL CHECK (role IN ('APPRAISER', 'MANAGER', 'ADMIN')),
    created_at    timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT app_user_email_uq UNIQUE (email)
);
