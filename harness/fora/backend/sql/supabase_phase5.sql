-- Phase 5: Auth + Database schema
-- Run in Supabase SQL editor.

-- Projects
CREATE TABLE IF NOT EXISTS projects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  model_type TEXT NOT NULL,
  parameters JSONB DEFAULT '{}',
  state JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- User settings
CREATE TABLE IF NOT EXISTS user_settings (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  settings JSONB NOT NULL DEFAULT '{}'
);

-- Conversation history
CREATE TABLE IF NOT EXISTS conversations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
  project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
  messages JSONB DEFAULT '[]',
  summary TEXT DEFAULT '',
  created_at TIMESTAMPTZ DEFAULT now()
);

-- Row Level Security
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users own their projects" ON projects;
CREATE POLICY "Users own their projects" ON projects
  FOR ALL USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users own their settings" ON user_settings;
CREATE POLICY "Users own their settings" ON user_settings
  FOR ALL USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users own their conversations" ON conversations;
CREATE POLICY "Users own their conversations" ON conversations
  FOR ALL USING (auth.uid() = user_id);
