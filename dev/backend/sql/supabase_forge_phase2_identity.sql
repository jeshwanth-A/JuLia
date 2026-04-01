-- ==========================================================================
-- Forge Phase 2: Identity and Account Authority
-- Run after the baseline auth/project migrations and before public beta cutover.
-- ==========================================================================

CREATE TABLE IF NOT EXISTS forge_account_identity (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email TEXT NOT NULL DEFAULT '',
  username TEXT NOT NULL,
  username_normalized TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL DEFAULT '',
  member_number BIGINT NOT NULL UNIQUE,
  roles JSONB NOT NULL DEFAULT '["buyer"]'::jsonb,
  auth_provider_hints JSONB NOT NULL DEFAULT '[]'::jsonb,
  username_last_changed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_forge_account_identity_username
  ON forge_account_identity(username_normalized);

CREATE UNIQUE INDEX IF NOT EXISTS idx_forge_account_identity_member_number
  ON forge_account_identity(member_number);

ALTER TABLE forge_account_identity ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can read own Forge identity" ON forge_account_identity
  FOR SELECT USING (auth.uid() = user_id);

CREATE POLICY "Users can update own Forge identity" ON forge_account_identity
  FOR UPDATE USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Service role full access on forge_account_identity" ON forge_account_identity
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- Username reservations and founder bootstrap are enforced in backend authority
-- code so the first verified founder account can claim `j` and member `0`,
-- while `a` and member `1` remain reserved until explicitly claimed.
