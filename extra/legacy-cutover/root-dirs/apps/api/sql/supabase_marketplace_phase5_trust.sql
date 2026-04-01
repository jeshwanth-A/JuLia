-- ==========================================================================
-- Marketplace Phase 5: Store Trust, Reviews, Ratings, and Moderation
-- Run after supabase_marketplace_phase4_finance.sql
-- ==========================================================================

-- --------------------------------------------------------------------------
-- package_listing moderation metadata
-- --------------------------------------------------------------------------

ALTER TABLE package_listing
  ADD COLUMN IF NOT EXISTS moderation_state JSONB NOT NULL DEFAULT '{}';

-- --------------------------------------------------------------------------
-- seller_profile suspension context
-- --------------------------------------------------------------------------

ALTER TABLE seller_profile
  ADD COLUMN IF NOT EXISTS suspension_reason TEXT NOT NULL DEFAULT '';

-- --------------------------------------------------------------------------
-- package_submission moderation workflow enrichments
-- --------------------------------------------------------------------------

ALTER TABLE package_submission
  ADD COLUMN IF NOT EXISTS appeal_state TEXT NOT NULL DEFAULT 'none',
  ADD COLUMN IF NOT EXISTS appeal_reason TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS appealed_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS policy_report JSONB NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS risk_summary JSONB NOT NULL DEFAULT '[]',
  ADD COLUMN IF NOT EXISTS review_notes JSONB NOT NULL DEFAULT '[]';

-- --------------------------------------------------------------------------
-- listing_review_decision metadata for audit detail
-- --------------------------------------------------------------------------

ALTER TABLE listing_review_decision
  ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}';

-- --------------------------------------------------------------------------
-- marketplace_review moderation and edit history
-- --------------------------------------------------------------------------

ALTER TABLE marketplace_review
  ADD COLUMN IF NOT EXISTS listing_plugin_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS moderation_reason TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS edit_history JSONB NOT NULL DEFAULT '[]';

CREATE INDEX IF NOT EXISTS idx_marketplace_review_listing_plugin
  ON marketplace_review(listing_plugin_id);

-- --------------------------------------------------------------------------
-- review_report resolution detail
-- --------------------------------------------------------------------------

ALTER TABLE review_report
  ADD COLUMN IF NOT EXISTS resolution_note TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ;
