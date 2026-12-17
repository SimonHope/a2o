-- The day a customer's next billing round starts: 25 = bills from the 25th on belong to next month,
-- 0 = the round ends with the month, empty = no round, so a bill is due on its own date.
ALTER TABLE customers ADD cutoff_day integer CHECK (cutoff_day BETWEEN 0 AND 31);

-- Issued bills. They are never edited or deleted, only canceled, and a canceled bill keeps its number.
-- Returns have negative quantities and amounts, as in KAcc.
CREATE TABLE sales (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    number text NOT NULL UNIQUE,
    is_return boolean NOT NULL,
    vat boolean NOT NULL,
    bill_date date NOT NULL,
    due_date date,
    includes_vat boolean NOT NULL,
    cash boolean NOT NULL,
    -- The customer as it was on the day: an old bill must not change when the customer moves.
    customer_id bigint NOT NULL REFERENCES customers,
    customer_code text NOT NULL,
    customer_name text NOT NULL,
    address1 text NOT NULL,
    address2 text NOT NULL,
    phone text NOT NULL,
    tax_id text NOT NULL,
    branch text NOT NULL,
    term_days integer NOT NULL,
    cutoff_day integer,
    salesperson text NOT NULL,
    po text NOT NULL,
    remarks text NOT NULL,
    deduct numeric NOT NULL CHECK (deduct >= 0),
    -- VAT percent on a VAT bill. On other bills, KAcc's percentage added to (or taken off) the total.
    rate numeric NOT NULL,
    before_tax numeric NOT NULL,
    tax numeric NOT NULL,
    total numeric NOT NULL,
    original_no text NOT NULL DEFAULT '',
    original_date date,
    original_value numeric,
    original_total numeric,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES users,
    canceled_at timestamptz,
    canceled_by bigint REFERENCES users,
    cancel_reason text NOT NULL DEFAULT '',
    CHECK (total = before_tax + tax),
    CHECK (is_return = (original_no <> ''))
);
CREATE INDEX ON sales (bill_date);
CREATE INDEX ON sales (customer_code);
CREATE INDEX ON sales (original_no) WHERE is_return;

CREATE TABLE sale_lines (
    sale_id bigint NOT NULL REFERENCES sales,
    line integer NOT NULL,
    product_id bigint REFERENCES products,
    code text NOT NULL,
    part_no text NOT NULL,
    detail text NOT NULL,
    unit text NOT NULL,
    qty numeric NOT NULL,
    price numeric NOT NULL,
    discounts numeric[] NOT NULL,
    amount numeric NOT NULL,
    cost numeric,
    PRIMARY KEY (sale_id, line)
);
CREATE INDEX ON sale_lines (product_id);
