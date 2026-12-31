CREATE TABLE deals (
    id TEXT PRIMARY KEY,
    account TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount >= 0),
    stage TEXT NOT NULL,
    close_date TEXT NOT NULL,
    next_step TEXT NOT NULL,
    last_activity TEXT,
    owner TEXT NOT NULL,
    contact_count INTEGER,  -- Filled only by an imported file. The sample uses the contacts table.
    has_buyer INTEGER
);
CREATE TABLE contacts (
    deal_id TEXT NOT NULL REFERENCES deals(id),
    contact_id TEXT NOT NULL,
    role TEXT NOT NULL,
    PRIMARY KEY(deal_id, contact_id)
);
