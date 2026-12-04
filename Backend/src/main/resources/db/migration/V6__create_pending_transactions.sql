-- PENDING_TRANSACTION: bank / wallet SMS the SMS model read as a transaction, waiting for the user to confirm or
-- ignore them (Figma 04, SMS Capture). Flyway applies this on every start (local run and Docker alike).
--
--   POST /api/v1/sms/parse                      -> one row, status 'pending' (OTPs, ads, ... are never stored)
--   POST /api/v1/sms/pending/{id}/confirm       -> a TRANSACTION (source 'sms'), this row 'confirmed' + transaction_id
--   POST /api/v1/sms/pending/{id}/ignore        -> this row 'ignored'
--
-- Fields are what the model read, unchanged; the user's corrections go into the TRANSACTION when confirming.
-- body_sha256 makes the same SMS sent twice (a retry, a second paste) return the row already stored.

CREATE TABLE pending_transactions (
    id              UUID                     PRIMARY KEY,
    user_id         UUID                     NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    sender          VARCHAR(60),
    body            TEXT                     NOT NULL,
    body_sha256     CHAR(64)                 NOT NULL,
    -- What the SMS model read.
    model_type      VARCHAR(16)              NOT NULL,
    direction       VARCHAR(3),
    amount          NUMERIC(14, 2),
    currency        CHAR(3),
    fee             NUMERIC(14, 2),
    balance_after   NUMERIC(14, 2),
    merchant        VARCHAR(120),
    channel         VARCHAR(16),
    sms_date        DATE,
    sms_time        TIME,
    account_last4   VARCHAR(16),
    confidence      REAL                     NOT NULL,
    -- The user's account whose card matched account_last4, if exactly one did.
    account_id      UUID                     REFERENCES accounts (id) ON DELETE SET NULL,
    -- Review.
    status          VARCHAR(10)              NOT NULL DEFAULT 'pending',
    transaction_id  UUID                     REFERENCES transactions (id) ON DELETE SET NULL,
    resolved_at     TIMESTAMP WITH TIME ZONE,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT ck_pending_transactions_status CHECK (status IN ('pending', 'confirmed', 'ignored')),
    CONSTRAINT ck_pending_transactions_model_type CHECK (model_type IN
        ('debit', 'credit', 'transfer_out', 'transfer_in', 'atm_withdrawal', 'bill_payment', 'other')),
    CONSTRAINT ck_pending_transactions_direction CHECK (direction IS NULL OR direction IN ('IN', 'OUT')),
    CONSTRAINT ck_pending_transactions_amount CHECK (amount IS NULL OR amount > 0),
    CONSTRAINT ck_pending_transactions_fee CHECK (fee IS NULL OR fee >= 0),
    CONSTRAINT ck_pending_transactions_confidence CHECK (confidence BETWEEN 0 AND 1),
    -- Only a confirmed row has a transaction; a pending row is not resolved yet.
    CONSTRAINT ck_pending_transactions_resolution CHECK (
        (status = 'pending' AND resolved_at IS NULL AND transaction_id IS NULL) OR
        (status = 'ignored' AND resolved_at IS NOT NULL AND transaction_id IS NULL) OR
        (status = 'confirmed' AND resolved_at IS NOT NULL)),
    CONSTRAINT uk_pending_transactions_user_body UNIQUE (user_id, body_sha256)
);

CREATE INDEX ix_pending_transactions_user_status ON pending_transactions (user_id, status, created_at DESC);
