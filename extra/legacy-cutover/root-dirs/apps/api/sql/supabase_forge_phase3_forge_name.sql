-- ==========================================================================
-- Forge Phase 3: Immutable Forge name
-- Run after supabase_forge_phase2_identity.sql.
-- ==========================================================================

ALTER TABLE forge_account_identity
  ADD COLUMN IF NOT EXISTS forge_name TEXT NOT NULL DEFAULT '';

ALTER TABLE forge_account_identity
  ADD COLUMN IF NOT EXISTS forge_name_normalized TEXT NOT NULL DEFAULT '';

ALTER TABLE forge_account_identity
  ADD COLUMN IF NOT EXISTS forge_name_set_at TIMESTAMPTZ;

CREATE UNIQUE INDEX IF NOT EXISTS idx_forge_account_identity_forge_name
  ON forge_account_identity(forge_name_normalized)
  WHERE forge_name_normalized <> '';
