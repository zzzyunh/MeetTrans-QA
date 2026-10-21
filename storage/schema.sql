PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT, file_type TEXT NOT NULL,
 created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS chunks (
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 text TEXT NOT NULL, page INTEGER, section TEXT, vector_blob BLOB, created_at REAL NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
 chunk_id UNINDEXED, document_name, section, text);
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY, name TEXT, persona_context TEXT, session_context TEXT, started_at REAL, ended_at REAL);
CREATE TABLE IF NOT EXISTS transcripts (
 id TEXT PRIMARY KEY, session_id TEXT, text TEXT NOT NULL, language TEXT,
 start_time REAL, end_time REAL, source TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS qa_events (
 id TEXT PRIMARY KEY, session_id TEXT, question TEXT NOT NULL, answer TEXT, confidence REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS meetings (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, state TEXT NOT NULL,
 started_at REAL NOT NULL, ended_at REAL, revision INTEGER NOT NULL DEFAULT 0,
 live_summary TEXT NOT NULL DEFAULT '', final_summary TEXT NOT NULL DEFAULT '',
 summary_error TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS meeting_transcripts (
 seq INTEGER PRIMARY KEY AUTOINCREMENT,
 meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
 event_id TEXT NOT NULL, text TEXT NOT NULL, language TEXT, created_at REAL NOT NULL,
 speaker TEXT, confidence REAL NOT NULL DEFAULT 0, speaker_status TEXT NOT NULL DEFAULT 'pending',
 UNIQUE(meeting_id,event_id));
CREATE INDEX IF NOT EXISTS meeting_transcript_order ON meeting_transcripts(meeting_id,seq);
CREATE TABLE IF NOT EXISTS meeting_speakers (
 meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
 speaker TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(meeting_id,speaker));
PRAGMA user_version=2;
