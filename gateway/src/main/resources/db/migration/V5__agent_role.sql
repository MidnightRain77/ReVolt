-- Service accounts for orchestrator agents (CLAUDE.md §15 Agent tools).
--
-- The role column is a CHECK constraint, not a PostgreSQL enum, so widening it is a drop/add.
-- AGENT accounts may only reach /api/agent/**; every human endpoint's @PreAuthorize excludes them.

ALTER TABLE app_user DROP CONSTRAINT app_user_role_check;

ALTER TABLE app_user
    ADD CONSTRAINT app_user_role_check
        CHECK (role IN ('APPRAISER', 'MANAGER', 'ADMIN', 'AGENT'));

COMMENT ON COLUMN app_user.role IS
    'APPRAISER | MANAGER | ADMIN | AGENT (service account for orchestrator tools)';
