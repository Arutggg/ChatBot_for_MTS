-- Схема хранения диалогов, заявок и событий (SQLite; для PostgreSQL заменить TEXT-даты на TIMESTAMPTZ)

CREATE TABLE IF NOT EXISTS sessions (
    session_id   TEXT PRIMARY KEY,
    visit_id     TEXT,
    started_at   TEXT NOT NULL,
    ended_at     TEXT,
    entry_page   TEXT,
    utm_source   TEXT,
    segment      TEXT,                -- S1..S5, определяется ботом
    reset_from   TEXT                 -- session_id, из которой пришли по «Новый диалог»
);

CREATE TABLE IF NOT EXISTS messages (
    msg_id       TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    ts           TEXT NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('user','bot')),
    turn_n       INTEGER NOT NULL,
    msg_type     TEXT,                -- для bot: answer / clarify / no_answer / out_of_scope / offer / confirm
    intent       TEXT,
    n_words      INTEGER,
    latency_ms   INTEGER,             -- только bot
    retrieval_ms INTEGER,
    llm_ms       INTEGER,
    top_score    REAL,                -- score top-1 документа после реранка
    kb_doc_ids   TEXT,                -- JSON-массив
    feedback     INTEGER              -- 1 / -1 / NULL
);

CREATE TABLE IF NOT EXISTS leads (
    lead_id      TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    created_at   TEXT NOT NULL,
    name         TEXT,                -- ПДн: доступ только у CRM-роли
    phone        TEXT,                -- ПДн
    company      TEXT,
    segment      TEXT NOT NULL,
    task_summary TEXT,
    n_facts      INTEGER,
    lead_score   INTEGER,
    temperature  TEXT,
    summary_json TEXT
);

CREATE TABLE IF NOT EXISTS events (
    event_id     TEXT PRIMARY KEY,
    ts           TEXT NOT NULL,
    visit_id     TEXT,
    session_id   TEXT,
    event_name   TEXT NOT NULL,       -- см. docs/07_metrics.md, §7.3
    props        TEXT                 -- JSON
);

CREATE INDEX IF NOT EXISTS ix_messages_session ON messages(session_id);
CREATE INDEX IF NOT EXISTS ix_events_name_ts ON events(event_name, ts);
