-- ==========================================================================
-- Marketplace Phase 4: Commerce Core Backend and Finance Truth
-- Run after supabase_marketplace_phase2.sql
-- ==========================================================================

-- --------------------------------------------------------------------------
-- plan_billing_state enrichments for persisted checkout state
-- --------------------------------------------------------------------------

ALTER TABLE plan_billing_state
  ADD COLUMN IF NOT EXISTS billing_provider TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pending_plan_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pending_checkout_session_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pending_checkout_url TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pending_started_at TIMESTAMPTZ;

-- --------------------------------------------------------------------------
-- seller_stripe_account operational status columns
-- --------------------------------------------------------------------------

ALTER TABLE seller_stripe_account
  ADD COLUMN IF NOT EXISTS charges_enabled BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS payouts_enabled BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS details_submitted BOOLEAN NOT NULL DEFAULT false;

-- --------------------------------------------------------------------------
-- marketplace_order receipt-grade and seller bridge fields
-- --------------------------------------------------------------------------

ALTER TABLE marketplace_order
  ADD COLUMN IF NOT EXISTS order_kind TEXT NOT NULL DEFAULT 'plugin_purchase',
  ADD COLUMN IF NOT EXISTS refunded_cents INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS primary_listing_plugin_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS primary_listing_name TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS seller_id UUID,
  ADD COLUMN IF NOT EXISTS seller_user_id UUID,
  ADD COLUMN IF NOT EXISTS seller_display_name TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS plan_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS finance_metadata JSONB NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS idx_marketplace_order_checkout_session
  ON marketplace_order(stripe_checkout_session_id);
CREATE INDEX IF NOT EXISTS idx_marketplace_order_payment_intent
  ON marketplace_order(stripe_payment_intent_id);
CREATE INDEX IF NOT EXISTS idx_marketplace_order_primary_listing_plugin
  ON marketplace_order(primary_listing_plugin_id);

-- --------------------------------------------------------------------------
-- order_line bridge fields while plugin_marketplace remains authoritative
-- --------------------------------------------------------------------------

ALTER TABLE order_line
  ADD COLUMN IF NOT EXISTS listing_plugin_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS listing_name TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS seller_user_id UUID,
  ADD COLUMN IF NOT EXISTS seller_display_name TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_order_line_listing_plugin
  ON order_line(listing_plugin_id);

-- --------------------------------------------------------------------------
-- payment_event allows seller/account events that are not tied to an order
-- --------------------------------------------------------------------------

ALTER TABLE payment_event
  ALTER COLUMN order_id DROP NOT NULL;

ALTER TABLE payment_event
  ADD COLUMN IF NOT EXISTS seller_id UUID;

CREATE INDEX IF NOT EXISTS idx_payment_event_stripe_event
  ON payment_event(stripe_event_id);

-- --------------------------------------------------------------------------
-- entitlement bridge field for stable plugin ids in public APIs
-- --------------------------------------------------------------------------

ALTER TABLE entitlement
  ADD COLUMN IF NOT EXISTS listing_plugin_id TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_entitlement_listing_plugin
  ON entitlement(listing_plugin_id);

-- --------------------------------------------------------------------------
-- payout ledger enrichments for refund/debit truth
-- --------------------------------------------------------------------------

ALTER TABLE payout_ledger_entry
  ADD COLUMN IF NOT EXISTS seller_user_id UUID,
  ADD COLUMN IF NOT EXISTS refund_amount_cents INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_payout_ledger_transfer
  ON payout_ledger_entry(stripe_transfer_id);
