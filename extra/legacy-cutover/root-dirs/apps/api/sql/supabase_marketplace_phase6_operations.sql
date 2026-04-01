-- Marketplace Phase 6 - seller/admin operational backend
-- Adds durable audit, notification, and account override primitives.

ALTER TABLE account_plan
  ADD COLUMN IF NOT EXISTS quota_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS upload_policy_overrides JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE IF NOT EXISTS marketplace_audit_event (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  actor_user_id UUID NOT NULL,
  actor_role TEXT NOT NULL,
  action_type TEXT NOT NULL,
  target_type TEXT NOT NULL,
  target_id TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_marketplace_audit_actor
  ON marketplace_audit_event(actor_user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_marketplace_audit_action
  ON marketplace_audit_event(action_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_marketplace_audit_target
  ON marketplace_audit_event(target_type, target_id);

ALTER TABLE marketplace_audit_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on marketplace_audit_event"
  ON marketplace_audit_event FOR ALL
  USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE TABLE IF NOT EXISTS marketplace_notification_event (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  audience_type TEXT NOT NULL,
  audience_id TEXT NOT NULL DEFAULT '',
  event_type TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  severity TEXT NOT NULL DEFAULT 'info',
  related_type TEXT NOT NULL DEFAULT '',
  related_id TEXT NOT NULL DEFAULT '',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  read_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_marketplace_notification_audience
  ON marketplace_notification_event(audience_type, audience_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_marketplace_notification_event_type
  ON marketplace_notification_event(event_type, created_at DESC);

ALTER TABLE marketplace_notification_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on marketplace_notification_event"
  ON marketplace_notification_event FOR ALL
  USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');
