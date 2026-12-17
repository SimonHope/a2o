-- Billing notes to customers (ใบวางบิล): one per customer, book and billing round. Never edited, only
-- canceled, which frees their bills for a new note.
CREATE TABLE billing_notes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run uuid NOT NULL,  -- notes made with one click; also stops the same click from working twice
    number text NOT NULL UNIQUE,
    vat boolean NOT NULL,
    round date NOT NULL CHECK (extract(day FROM round) = 1),
    note_date date NOT NULL,
    customer_id bigint NOT NULL REFERENCES customers,
    customer_code text NOT NULL,
    customer_name text NOT NULL,
    address1 text NOT NULL,
    address2 text NOT NULL,
    tax_id text NOT NULL,
    branch text NOT NULL,
    total numeric NOT NULL CHECK (total > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES users,
    canceled_at timestamptz,
    canceled_by bigint REFERENCES users,
    cancel_reason text NOT NULL DEFAULT '',
    UNIQUE (run, customer_id, vat)
);
CREATE INDEX ON billing_notes (customer_code);

-- Bills are copied and found by number, because some are KAcc's and `kacc9` is rebuilt on every load.
CREATE TABLE billing_note_lines (
    note_id bigint NOT NULL REFERENCES billing_notes,
    line integer NOT NULL,
    number text NOT NULL,
    is_return boolean NOT NULL,
    bill_date date NOT NULL,
    due_date date,
    before_tax numeric NOT NULL,
    tax numeric NOT NULL,
    total numeric NOT NULL,
    PRIMARY KEY (note_id, line)
);
CREATE INDEX ON billing_note_lines (number);
