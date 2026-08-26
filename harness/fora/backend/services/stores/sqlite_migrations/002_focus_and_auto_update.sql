-- Focus: scoped sub-project within a project.
-- A focus provides bounded instructions and memory scope
-- without creating a separate project.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS focuses (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  owner_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  instructions TEXT NOT NULL DEFAULT '',
  auto_update_instructions INTEGER NOT NULL DEFAULT 1,
  is_active INTEGER NOT NULL DEFAULT 0,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_focuses_project ON focuses(project_id, owner_user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_focuses_active ON focuses(project_id, owner_user_id, is_active);
CREATE UNIQUE INDEX IF NOT EXISTS idx_focuses_project_name ON focuses(project_id, owner_user_id, name);

-- Add auto_update_instructions to projects (project-level toggle).
-- Default 1 = Fora auto-updates instructions.
ALTER TABLE projects ADD COLUMN auto_update_instructions INTEGER NOT NULL DEFAULT 1;

-- Add optional focus_id to sessions so sessions can be scoped to a focus.
ALTER TABLE sessions ADD COLUMN focus_id TEXT REFERENCES focuses(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_sessions_focus ON sessions(focus_id, created_at DESC);

-- Add optional focus_id to memories so memory can be scoped to a focus.
ALTER TABLE memories ADD COLUMN focus_id TEXT REFERENCES focuses(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_memories_focus ON memories(focus_id, record_kind, created_at DESC);
