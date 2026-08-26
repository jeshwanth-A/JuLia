-- Phase 6: plugin marketplace metadata persistence
-- Run after supabase_phase5.sql

CREATE TABLE IF NOT EXISTS plugin_marketplace (
  plugin_id TEXT PRIMARY KEY,
  price_cents INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'usd',
  download_url TEXT NOT NULL DEFAULT '',
  uploaded_by TEXT NOT NULL DEFAULT '',
  uploaded_at TIMESTAMPTZ,
  signature_sha256 TEXT NOT NULL DEFAULT '',
  compatibility JSONB NOT NULL DEFAULT '{}'
);

ALTER TABLE plugin_marketplace ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Plugin marketplace read access" ON plugin_marketplace;
CREATE POLICY "Plugin marketplace read access" ON plugin_marketplace
  FOR SELECT USING (true);

DROP POLICY IF EXISTS "Plugin marketplace service writes" ON plugin_marketplace;
CREATE POLICY "Plugin marketplace service writes" ON plugin_marketplace
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

