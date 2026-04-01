-- ==========================================================================
-- Marketplace Phase 2: Commerce Domain Schema
-- Run after supabase_phase6_plugin_marketplace.sql
-- Canonical ADR: extra/docs/adr/marketplace-domain-contract-freeze.md
-- ==========================================================================

-- --------------------------------------------------------------------------
-- E-1: user_profile (extends Supabase auth.users with marketplace fields)
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS marketplace_user_profile (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  display_name TEXT NOT NULL DEFAULT '',
  avatar_url TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE marketplace_user_profile ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own profile" ON marketplace_user_profile
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users can update own profile" ON marketplace_user_profile
  FOR UPDATE USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on user_profile" ON marketplace_user_profile
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-2: account_plan
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS account_plan (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  plan_tier TEXT NOT NULL DEFAULT 'free' CHECK (plan_tier IN ('free', 'pro', 'enterprise')),
  billing_cycle TEXT NOT NULL DEFAULT 'monthly' CHECK (billing_cycle IN ('monthly', 'annual', 'custom')),
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  trial_ends_at TIMESTAMPTZ,
  stripe_customer_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE account_plan ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own plan" ON account_plan
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on account_plan" ON account_plan
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-3: plan_billing_state
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS plan_billing_state (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  stripe_customer_id TEXT,
  stripe_subscription_id TEXT,
  payment_method_last4 TEXT,
  payment_method_brand TEXT,
  last_charge_at TIMESTAMPTZ,
  next_renewal_at TIMESTAMPTZ,
  status TEXT NOT NULL DEFAULT 'inactive' CHECK (status IN ('inactive', 'active', 'past_due', 'cancelled', 'paused')),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE plan_billing_state ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own billing state" ON plan_billing_state
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on plan_billing_state" ON plan_billing_state
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-4: security_session
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS security_session (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  device_fingerprint TEXT NOT NULL DEFAULT '',
  ip_address INET,
  user_agent TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_active_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked BOOLEAN NOT NULL DEFAULT false,
  revoked_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_security_session_user ON security_session(user_id);
ALTER TABLE security_session ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own sessions" ON security_session
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users can revoke own sessions" ON security_session
  FOR UPDATE USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on security_session" ON security_session
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-5: quota_policy
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS quota_policy (
  plan_tier TEXT PRIMARY KEY CHECK (plan_tier IN ('free', 'pro', 'enterprise')),
  max_active_projects INTEGER NOT NULL DEFAULT 3,
  max_storage_bytes BIGINT NOT NULL DEFAULT 524288000,  -- 500 MB
  max_upload_bandwidth_day_bytes BIGINT NOT NULL DEFAULT 104857600,  -- 100 MB
  max_file_size_bytes BIGINT NOT NULL DEFAULT 26214400, -- 25 MB
  allowed_media_types JSONB NOT NULL DEFAULT '["image/*","text/*","application/pdf","application/json"]',
  upload_rate_limit_count INTEGER NOT NULL DEFAULT 30,
  upload_rate_limit_window_seconds INTEGER NOT NULL DEFAULT 300
);

ALTER TABLE quota_policy ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Quota policy public read" ON quota_policy FOR SELECT USING (true);
CREATE POLICY "Service role full access on quota_policy" ON quota_policy
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- Seed default quota policies
INSERT INTO quota_policy (plan_tier, max_active_projects, max_storage_bytes, max_upload_bandwidth_day_bytes, max_file_size_bytes, upload_rate_limit_count)
VALUES
  ('free',       3,  524288000,   104857600,   26214400,  30),
  ('pro',       25, 53687091200, 5368709120,  524288000, 120),
  ('enterprise', 100, 536870912000, 53687091200, 5368709120, 600)
ON CONFLICT (plan_tier) DO NOTHING;

-- --------------------------------------------------------------------------
-- E-6: quota_snapshot
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS quota_snapshot (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  storage_used_bytes BIGINT NOT NULL DEFAULT 0,
  active_project_count INTEGER NOT NULL DEFAULT 0,
  daily_upload_bytes BIGINT NOT NULL DEFAULT 0,
  daily_upload_reset_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  computed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE quota_snapshot ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own quota" ON quota_snapshot
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on quota_snapshot" ON quota_snapshot
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-7: usage_metering_event
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS usage_metering_event (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  resource_type TEXT NOT NULL CHECK (resource_type IN ('storage', 'project', 'upload', 'bandwidth')),
  delta_bytes BIGINT NOT NULL DEFAULT 0,
  delta_count INTEGER NOT NULL DEFAULT 0,
  project_id UUID,
  event_source TEXT NOT NULL DEFAULT 'system',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_usage_event_user ON usage_metering_event(user_id, created_at DESC);
ALTER TABLE usage_metering_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on usage_metering_event" ON usage_metering_event
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-8: upload_policy (global, seeded from quota_policy per request)
-- Note: This is enforced in-code; table stores configurable overrides
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS upload_policy (
  plan_tier TEXT PRIMARY KEY CHECK (plan_tier IN ('free', 'pro', 'enterprise')),
  max_file_size_bytes BIGINT NOT NULL DEFAULT 26214400,
  allowed_mime_types JSONB NOT NULL DEFAULT '["image/*","text/*","application/pdf"]',
  rate_limit_count INTEGER NOT NULL DEFAULT 30,
  rate_limit_window_seconds INTEGER NOT NULL DEFAULT 300,
  abuse_escalation_threshold INTEGER NOT NULL DEFAULT 5
);

ALTER TABLE upload_policy ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Upload policy public read" ON upload_policy FOR SELECT USING (true);
CREATE POLICY "Service role full access on upload_policy" ON upload_policy
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-9: abuse_enforcement_state
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS abuse_enforcement_state (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  state TEXT NOT NULL DEFAULT 'normal' CHECK (state IN ('normal', 'warned', 'throttled', 'suspended', 'banned')),
  reason TEXT NOT NULL DEFAULT '',
  enforced_at TIMESTAMPTZ,
  review_by TEXT,
  escalation_history JSONB NOT NULL DEFAULT '[]',
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE abuse_enforcement_state ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own abuse state" ON abuse_enforcement_state
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on abuse_enforcement_state" ON abuse_enforcement_state
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-10: marketplace_project_settings
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS marketplace_project_settings (
  project_id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  default_model TEXT,
  default_agent TEXT,
  package_activation JSONB NOT NULL DEFAULT '[]',
  archive_state TEXT NOT NULL DEFAULT 'active' CHECK (archive_state IN ('active', 'archived')),
  theme TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_project_settings_user ON marketplace_project_settings(user_id);
ALTER TABLE marketplace_project_settings ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can access own project settings" ON marketplace_project_settings
  FOR ALL USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Service role full access on project_settings" ON marketplace_project_settings
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-11: project_budget_policy
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS project_budget_policy (
  project_id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  spend_warning_cents INTEGER NOT NULL DEFAULT 0,
  hard_cap_cents INTEGER NOT NULL DEFAULT 0,
  notification_email BOOLEAN NOT NULL DEFAULT true,
  notification_in_app BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE project_budget_policy ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can access own budget policy" ON project_budget_policy
  FOR ALL USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Service role full access on project_budget_policy" ON project_budget_policy
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-12: provider_usage_estimate
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS provider_usage_estimate (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  provider_name TEXT NOT NULL,
  estimated_cost_cents INTEGER NOT NULL DEFAULT 0,
  token_count INTEGER NOT NULL DEFAULT 0,
  period_start TIMESTAMPTZ,
  period_end TIMESTAMPTZ,
  accuracy_disclaimer BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_provider_usage_user ON provider_usage_estimate(user_id, created_at DESC);
ALTER TABLE provider_usage_estimate ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own usage estimates" ON provider_usage_estimate
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on provider_usage_estimate" ON provider_usage_estimate
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-13: seller_profile
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS seller_profile (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
  display_name TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '',
  website TEXT NOT NULL DEFAULT '',
  verified BOOLEAN NOT NULL DEFAULT false,
  approval_state TEXT NOT NULL DEFAULT 'pending' CHECK (approval_state IN ('pending', 'approved', 'suspended')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE seller_profile ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Public read approved sellers" ON seller_profile
  FOR SELECT USING (approval_state = 'approved');
CREATE POLICY "Sellers can read own profile" ON seller_profile
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Sellers can update own profile" ON seller_profile
  FOR UPDATE USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on seller_profile" ON seller_profile
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-14: seller_stripe_account
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS seller_stripe_account (
  seller_id UUID PRIMARY KEY REFERENCES seller_profile(id) ON DELETE CASCADE,
  stripe_account_id TEXT NOT NULL DEFAULT '',
  onboarding_status TEXT NOT NULL DEFAULT 'pending' CHECK (onboarding_status IN ('pending', 'active', 'restricted', 'disabled')),
  capabilities JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE seller_stripe_account ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Sellers can read own stripe account" ON seller_stripe_account
  FOR SELECT USING (
    seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid())
  );
CREATE POLICY "Service role full access on seller_stripe_account" ON seller_stripe_account
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-15: package_listing
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS package_listing (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  seller_id UUID NOT NULL REFERENCES seller_profile(id) ON DELETE CASCADE,
  slug TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'general',
  icon_url TEXT NOT NULL DEFAULT '',
  price_cents INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'usd',
  current_version_id UUID,
  visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('public', 'unlisted', 'private')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_listing_seller ON package_listing(seller_id);
CREATE INDEX IF NOT EXISTS idx_listing_visibility ON package_listing(visibility);
ALTER TABLE package_listing ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Public read approved listings" ON package_listing
  FOR SELECT USING (visibility = 'public');
CREATE POLICY "Sellers can manage own listings" ON package_listing
  FOR ALL USING (
    seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid())
  )
  WITH CHECK (
    seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid())
  );
CREATE POLICY "Service role full access on package_listing" ON package_listing
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-16: package_listing_version
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS package_listing_version (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  listing_id UUID NOT NULL REFERENCES package_listing(id) ON DELETE CASCADE,
  semver TEXT NOT NULL DEFAULT '0.1.0',
  changelog TEXT NOT NULL DEFAULT '',
  package_hash TEXT NOT NULL DEFAULT '',
  download_url TEXT NOT NULL DEFAULT '',
  compatibility JSONB NOT NULL DEFAULT '{}',
  file_size_bytes BIGINT NOT NULL DEFAULT 0,
  review_required BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_version_listing ON package_listing_version(listing_id);
ALTER TABLE package_listing_version ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Public read versions of public listings" ON package_listing_version
  FOR SELECT USING (
    listing_id IN (SELECT id FROM package_listing WHERE visibility = 'public')
  );
CREATE POLICY "Sellers can manage own versions" ON package_listing_version
  FOR ALL USING (
    listing_id IN (SELECT id FROM package_listing WHERE seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid()))
  )
  WITH CHECK (
    listing_id IN (SELECT id FROM package_listing WHERE seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid()))
  );
CREATE POLICY "Service role full access on package_listing_version" ON package_listing_version
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-17: package_submission
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS package_submission (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  listing_id UUID NOT NULL REFERENCES package_listing(id) ON DELETE CASCADE,
  version_id UUID REFERENCES package_listing_version(id),
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'submitted', 'under_review', 'approved', 'rejected', 'published', 'suspended')),
  submitted_at TIMESTAMPTZ,
  reviewer_id UUID,
  decision_at TIMESTAMPTZ,
  rejection_reason TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_submission_listing ON package_submission(listing_id);
CREATE INDEX IF NOT EXISTS idx_submission_status ON package_submission(status);
ALTER TABLE package_submission ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Sellers can read own submissions" ON package_submission
  FOR SELECT USING (
    listing_id IN (SELECT id FROM package_listing WHERE seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid()))
  );
CREATE POLICY "Service role full access on package_submission" ON package_submission
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-18: listing_review_decision
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS listing_review_decision (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES package_submission(id) ON DELETE CASCADE,
  reviewer_id UUID NOT NULL,
  decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'needs_changes')),
  reason TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_review_decision_submission ON listing_review_decision(submission_id);
ALTER TABLE listing_review_decision ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on listing_review_decision" ON listing_review_decision
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-19: marketplace_order
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS marketplace_order (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  buyer_user_id UUID NOT NULL REFERENCES auth.users(id),
  order_number TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'payment_failed', 'refunded', 'disputed')),
  total_cents INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'usd',
  platform_fee_cents INTEGER NOT NULL DEFAULT 0,
  tax_cents INTEGER NOT NULL DEFAULT 0,
  stripe_payment_intent_id TEXT,
  stripe_checkout_session_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_order_buyer ON marketplace_order(buyer_user_id, created_at DESC);
ALTER TABLE marketplace_order ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Buyers can read own orders" ON marketplace_order
  FOR SELECT USING (auth.uid() = buyer_user_id);
CREATE POLICY "Service role full access on marketplace_order" ON marketplace_order
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-20: order_line
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS order_line (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL REFERENCES marketplace_order(id) ON DELETE CASCADE,
  listing_id UUID NOT NULL REFERENCES package_listing(id),
  version_id UUID REFERENCES package_listing_version(id),
  seller_id UUID NOT NULL REFERENCES seller_profile(id),
  unit_price_cents INTEGER NOT NULL DEFAULT 0,
  quantity INTEGER NOT NULL DEFAULT 1,
  line_total_cents INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_order_line_order ON order_line(order_id);
ALTER TABLE order_line ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Buyers can read own order lines" ON order_line
  FOR SELECT USING (
    order_id IN (SELECT id FROM marketplace_order WHERE buyer_user_id = auth.uid())
  );
CREATE POLICY "Service role full access on order_line" ON order_line
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-21: payment_event
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS payment_event (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL REFERENCES marketplace_order(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  stripe_event_id TEXT NOT NULL UNIQUE,  -- idempotency key
  payload JSONB NOT NULL DEFAULT '{}',
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_payment_event_order ON payment_event(order_id);
ALTER TABLE payment_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on payment_event" ON payment_event
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-22: entitlement
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS entitlement (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  listing_id UUID NOT NULL REFERENCES package_listing(id),
  order_id UUID NOT NULL REFERENCES marketplace_order(id),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked', 'expired')),
  granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked_at TIMESTAMPTZ,
  revoke_reason TEXT,
  UNIQUE (user_id, listing_id)
);

CREATE INDEX IF NOT EXISTS idx_entitlement_user ON entitlement(user_id);
ALTER TABLE entitlement ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users can read own entitlements" ON entitlement
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Service role full access on entitlement" ON entitlement
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-23: review
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS marketplace_review (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  listing_id UUID NOT NULL REFERENCES package_listing(id),
  order_id UUID NOT NULL REFERENCES marketplace_order(id),
  rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
  title TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '',
  version_label TEXT NOT NULL DEFAULT '',
  moderation_state TEXT NOT NULL DEFAULT 'visible' CHECK (moderation_state IN ('visible', 'hidden', 'flagged')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, listing_id)
);

CREATE INDEX IF NOT EXISTS idx_review_listing ON marketplace_review(listing_id);
ALTER TABLE marketplace_review ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Public read visible reviews" ON marketplace_review
  FOR SELECT USING (moderation_state = 'visible');
CREATE POLICY "Users can read own reviews" ON marketplace_review
  FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users can manage own reviews" ON marketplace_review
  FOR ALL USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Service role full access on marketplace_review" ON marketplace_review
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-24: review_report
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS review_report (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  review_id UUID NOT NULL REFERENCES marketplace_review(id) ON DELETE CASCADE,
  reporter_user_id UUID NOT NULL REFERENCES auth.users(id),
  reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved', 'dismissed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_review_report_review ON review_report(review_id);
ALTER TABLE review_report ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on review_report" ON review_report
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-25: refund_case
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS refund_case (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL REFERENCES marketplace_order(id) ON DELETE CASCADE,
  reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'requested' CHECK (status IN ('requested', 'approved', 'denied', 'processed')),
  refund_amount_cents INTEGER NOT NULL DEFAULT 0,
  stripe_refund_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_refund_case_order ON refund_case(order_id);
ALTER TABLE refund_case ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Buyers can read own refund cases" ON refund_case
  FOR SELECT USING (
    order_id IN (SELECT id FROM marketplace_order WHERE buyer_user_id = auth.uid())
  );
CREATE POLICY "Service role full access on refund_case" ON refund_case
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-26: dispute_case
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS dispute_case (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL REFERENCES marketplace_order(id) ON DELETE CASCADE,
  stripe_dispute_id TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'won', 'lost')),
  reason TEXT NOT NULL DEFAULT '',
  evidence_due_by TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_dispute_case_order ON dispute_case(order_id);
ALTER TABLE dispute_case ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Buyers can read own dispute cases" ON dispute_case
  FOR SELECT USING (
    order_id IN (SELECT id FROM marketplace_order WHERE buyer_user_id = auth.uid())
  );
CREATE POLICY "Service role full access on dispute_case" ON dispute_case
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-27: payout_ledger_entry
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS payout_ledger_entry (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL REFERENCES marketplace_order(id) ON DELETE CASCADE,
  seller_id UUID NOT NULL REFERENCES seller_profile(id),
  gross_cents INTEGER NOT NULL DEFAULT 0,
  platform_fee_cents INTEGER NOT NULL DEFAULT 0,
  net_cents INTEGER NOT NULL DEFAULT 0,
  payout_status TEXT NOT NULL DEFAULT 'pending' CHECK (payout_status IN ('pending', 'in_transit', 'paid', 'failed')),
  stripe_transfer_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_payout_ledger_seller ON payout_ledger_entry(seller_id);
CREATE INDEX IF NOT EXISTS idx_payout_ledger_order ON payout_ledger_entry(order_id);
ALTER TABLE payout_ledger_entry ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Sellers can read own payout entries" ON payout_ledger_entry
  FOR SELECT USING (
    seller_id IN (SELECT id FROM seller_profile WHERE user_id = auth.uid())
  );
CREATE POLICY "Service role full access on payout_ledger_entry" ON payout_ledger_entry
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-28: tax_snapshot
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS tax_snapshot (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id UUID NOT NULL UNIQUE REFERENCES marketplace_order(id) ON DELETE CASCADE,
  tax_calculation_id TEXT,
  tax_amount_cents INTEGER NOT NULL DEFAULT 0,
  jurisdiction TEXT NOT NULL DEFAULT '',
  rate_percent NUMERIC(6,4) NOT NULL DEFAULT 0.0,
  tax_coverage TEXT NOT NULL DEFAULT 'supported' CHECK (tax_coverage IN ('supported', 'unsupported', 'exempt')),
  stripe_tax_calculation JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE tax_snapshot ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Buyers can read own tax snapshots" ON tax_snapshot
  FOR SELECT USING (
    order_id IN (SELECT id FROM marketplace_order WHERE buyer_user_id = auth.uid())
  );
CREATE POLICY "Service role full access on tax_snapshot" ON tax_snapshot
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- --------------------------------------------------------------------------
-- E-29: finance_reconciliation_run
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS finance_reconciliation_run (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at TIMESTAMPTZ,
  status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'passed', 'failed', 'needs_repair')),
  discrepancies JSONB NOT NULL DEFAULT '[]',
  repaired_count INTEGER NOT NULL DEFAULT 0
);

ALTER TABLE finance_reconciliation_run ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access on finance_reconciliation_run" ON finance_reconciliation_run
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

-- ==========================================================================
-- Migration note: The existing plugin_marketplace table is retained
-- read-only during migration. Data will be migrated to package_listing
-- and package_listing_version tables. Drop plugin_marketplace after
-- validation is complete.
-- ==========================================================================
