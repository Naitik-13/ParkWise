-- ParkWise Relational SQLite Schema
-- Matches the C99 console project rules:
--   Car Zone  : Slots 1-14  (Rs. 30/hour)
--   Bike Zone : Slots 15-20 (Rs. 15/hour)
--   Tickets   : Sequential IDs starting at 1001 (formatted PW-1001)

CREATE TABLE IF NOT EXISTS zones (
    code          TEXT PRIMARY KEY CHECK (code IN ('CAR', 'BIKE')),
    label         TEXT NOT NULL,
    rate_per_hour INTEGER NOT NULL CHECK (rate_per_hour > 0),
    slot_start    INTEGER NOT NULL CHECK (slot_start >= 1),
    slot_end      INTEGER NOT NULL CHECK (slot_end >= slot_start)
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id     INTEGER PRIMARY KEY CHECK (ticket_id >= 1001),
    slot_no       INTEGER NOT NULL REFERENCES parking_slots(slot_no),
    zone_code     TEXT NOT NULL REFERENCES zones(code),
    reg_no        TEXT NOT NULL,
    owner_name    TEXT NOT NULL,
    entry_time    INTEGER NOT NULL,
    exit_time     INTEGER,
    hours         INTEGER CHECK (hours IS NULL OR hours BETWEEN 1 AND 720),
    rate_per_hour INTEGER NOT NULL CHECK (rate_per_hour > 0),
    total_charge  INTEGER CHECK (total_charge IS NULL OR total_charge >= 0),
    status        TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'COMPLETED')),
    CHECK (
        (status = 'ACTIVE' AND exit_time IS NULL AND hours IS NULL AND total_charge IS NULL)
        OR
        (status = 'COMPLETED' AND exit_time IS NOT NULL AND hours IS NOT NULL AND total_charge IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS parking_slots (
    slot_no          INTEGER PRIMARY KEY CHECK (slot_no BETWEEN 1 AND 20),
    zone_code        TEXT NOT NULL REFERENCES zones(code),
    is_occupied      INTEGER NOT NULL DEFAULT 0 CHECK (is_occupied IN (0, 1)),
    active_ticket_id INTEGER UNIQUE REFERENCES tickets(ticket_id),
    CHECK (
        (is_occupied = 0 AND active_ticket_id IS NULL)
        OR
        (is_occupied = 1 AND active_ticket_id IS NOT NULL)
    )
);

-- Prevents the same registration number from being parked twice simultaneously.
CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_active_reg
    ON tickets(reg_no)
    WHERE status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_tickets_status_exit
    ON tickets(status, exit_time DESC);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admins (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    INTEGER,
    created_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    admin_id   INTEGER NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_expires
    ON sessions(expires_at);
