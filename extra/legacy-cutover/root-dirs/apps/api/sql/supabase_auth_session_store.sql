-- ==========================================================================
-- Auth session store hardening
-- Run after the base Supabase auth and marketplace migrations.
-- ==========================================================================

CREATE TABLE IF NOT EXISTS auth_security_session (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_active_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_auth_security_session_user
  ON auth_security_session(user_id, last_active_at DESC);

ALTER TABLE auth_security_session ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on auth_security_session" ON auth_security_session
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE TABLE IF NOT EXISTS auth_session_token (
  token_hash TEXT PRIMARY KEY,
  session_id TEXT REFERENCES auth_security_session(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL,
  token_type TEXT NOT NULL CHECK (token_type IN ('access', 'refresh')),
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_auth_session_token_user
  ON auth_session_token(user_id, token_type, expires_at DESC);

CREATE INDEX IF NOT EXISTS idx_auth_session_token_session
  ON auth_session_token(session_id, token_type);

ALTER TABLE auth_session_token ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on auth_session_token" ON auth_session_token
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE TABLE IF NOT EXISTS auth_password_reset_token (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_auth_password_reset_token_user
  ON auth_password_reset_token(user_id, expires_at DESC);

CREATE INDEX IF NOT EXISTS idx_auth_password_reset_token_expires
  ON auth_password_reset_token(expires_at);

ALTER TABLE auth_password_reset_token ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on auth_password_reset_token" ON auth_password_reset_token
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE TABLE IF NOT EXISTS auth_email_otp_challenge (
  id TEXT PRIMARY KEY,
  mode TEXT NOT NULL CHECK (mode IN ('signup', 'login')),
  email TEXT NOT NULL,
  user_id TEXT NOT NULL DEFAULT '',
  display_name TEXT NOT NULL DEFAULT '',
  requested_username TEXT NOT NULL DEFAULT '',
  user_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  pending_signup JSONB NOT NULL DEFAULT '{}'::jsonb,
  pending_auth_result JSONB NOT NULL DEFAULT '{}'::jsonb,
  code_hash TEXT NOT NULL,
  attempts_remaining INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_email_otp_challenge_email
  ON auth_email_otp_challenge(email, expires_at DESC);

CREATE INDEX IF NOT EXISTS idx_auth_email_otp_challenge_expires
  ON auth_email_otp_challenge(expires_at);

ALTER TABLE auth_email_otp_challenge ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on auth_email_otp_challenge" ON auth_email_otp_challenge
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE TABLE IF NOT EXISTS auth_rate_limit_event (
  id BIGSERIAL PRIMARY KEY,
  rate_key TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_auth_rate_limit_event_key_created
  ON auth_rate_limit_event(rate_key, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_auth_rate_limit_event_created
  ON auth_rate_limit_event(created_at);

ALTER TABLE auth_rate_limit_event ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on auth_rate_limit_event" ON auth_rate_limit_event
  FOR ALL USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

CREATE OR REPLACE FUNCTION consume_auth_rate_limit(
  p_rate_key TEXT,
  p_window_seconds INTEGER,
  p_max_attempts INTEGER
)
RETURNS TABLE (
  allowed BOOLEAN,
  attempt_count INTEGER,
  retry_after_seconds INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_key TEXT := COALESCE(p_rate_key, '');
  v_now TIMESTAMPTZ := now();
  v_window_seconds INTEGER := GREATEST(1, COALESCE(p_window_seconds, 60));
  v_max_attempts INTEGER := GREATEST(1, COALESCE(p_max_attempts, 20));
  v_window_start TIMESTAMPTZ := v_now - make_interval(secs => v_window_seconds);
  v_attempt_count INTEGER := 0;
  v_oldest TIMESTAMPTZ := NULL;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(v_key, 0));

  DELETE FROM auth_rate_limit_event
  WHERE rate_key = v_key
    AND created_at < v_window_start;

  SELECT COUNT(*), MIN(created_at)
    INTO v_attempt_count, v_oldest
  FROM auth_rate_limit_event
  WHERE rate_key = v_key;

  IF v_attempt_count >= v_max_attempts THEN
    RETURN QUERY
    SELECT
      FALSE,
      v_attempt_count,
      GREATEST(
        1,
        CEIL(
          EXTRACT(EPOCH FROM ((v_oldest + make_interval(secs => v_window_seconds)) - v_now))
        )::INTEGER
      );
    RETURN;
  END IF;

  INSERT INTO auth_rate_limit_event (rate_key, created_at)
  VALUES (v_key, v_now);

  RETURN QUERY SELECT TRUE, v_attempt_count + 1, 0;
END;
$$;

REVOKE ALL ON FUNCTION consume_auth_rate_limit(TEXT, INTEGER, INTEGER) FROM PUBLIC;
REVOKE ALL ON FUNCTION consume_auth_rate_limit(TEXT, INTEGER, INTEGER) FROM anon;
REVOKE ALL ON FUNCTION consume_auth_rate_limit(TEXT, INTEGER, INTEGER) FROM authenticated;
GRANT EXECUTE ON FUNCTION consume_auth_rate_limit(TEXT, INTEGER, INTEGER) TO service_role;
