PRAGMA foreign_keys = ON;
PRAGMA user_version = 1;

-- Calendar exists regardless of receipt. UTC ISO seconds ending in Z.
CREATE TABLE slots (
    scheduled_utc TEXT PRIMARY KEY,
    CHECK (substr(scheduled_utc, 12) IN ('00:30:00Z', '12:30:00Z'))
) WITHOUT ROWID;

CREATE TABLE targets (
    task TEXT CHECK (task IN ('D4','D5')),
    target_utc TEXT,
    end_utc TEXT NOT NULL,
    period TEXT NOT NULL CHECK (period IN ('2023-25','2026')),
    PRIMARY KEY (task, target_utc),
    CHECK (target_utc < end_utc)
) WITHOUT ROWID;

CREATE TABLE schedule (
    task TEXT,
    target_utc TEXT,
    cycle INTEGER CHECK (cycle BETWEEN 0 AND 3),
    scheduled_utc TEXT NOT NULL REFERENCES slots,
    PRIMARY KEY (task, target_utc, cycle),
    FOREIGN KEY (task, target_utc) REFERENCES targets,
    UNIQUE (scheduled_utc, task, target_utc),
    CHECK (scheduled_utc < target_utc)
) WITHOUT ROWID;

-- A nonassignable transmission is retained for accounting but supplies no cells.
CREATE TABLE messages (
    id INTEGER PRIMARY KEY,
    archive TEXT NOT NULL CHECK (archive IN ('iem','ncei')),
    member TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE CHECK (length(sha256)=64),
    scheduled_utc TEXT REFERENCES slots,
    issued_utc TEXT NOT NULL,
    stamp_utc TEXT NOT NULL,
    evidence TEXT NOT NULL CHECK (evidence IN ('wmo','modified')),
    ready_utc TEXT NOT NULL CHECK (ready_utc=max(issued_utc,stamp_utc)),
    status TEXT NOT NULL,
    UNIQUE (archive, member),
    UNIQUE (archive, scheduled_utc, ready_utc),
    UNIQUE (id, scheduled_utc),
    CHECK ((status IN ('retained','chosen','revision')) = (scheduled_utc IS NOT NULL))
);

-- Integer Kp thirds and probability percentage points. No observations.
CREATE TABLE cells (
    message_id INTEGER,
    scheduled_utc TEXT NOT NULL,
    task TEXT CHECK (task IN ('D4','D5')),
    target_utc TEXT,
    scaled INTEGER NOT NULL,
    PRIMARY KEY (message_id, task, target_utc),
    FOREIGN KEY (message_id, scheduled_utc) REFERENCES messages(id, scheduled_utc),
    FOREIGN KEY (scheduled_utc, task, target_utc) REFERENCES schedule(scheduled_utc, task, target_utc),
    CHECK (typeof(scaled)='integer' AND scaled BETWEEN 0 AND CASE WHEN task='D4' THEN 27 ELSE 100 END)
) WITHOUT ROWID;
CREATE INDEX cells_by_key ON cells (task,target_utc,scheduled_utc,message_id);
CREATE INDEX release_time ON messages (scheduled_utc,ready_utc);
