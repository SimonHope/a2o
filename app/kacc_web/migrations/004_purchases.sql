-- As for customers: 20 = bills from the 20th on belong to next month, 0 = the round ends with the month,
-- empty = no round, so a bill is due on the same day of the month its credit ends.
ALTER TABLE suppliers ADD cutoff_day integer CHECK (cutoff_day BETWEEN 0 AND 31);

-- KAcc's two stock figures at the last load_masters. on_hand() adds what moved here since.
ALTER TABLE products ADD opening_vat numeric NOT NULL DEFAULT 0, ADD opening_nonvat numeric NOT NULL DEFAULT 0;

-- Orders to suppliers. Never edited; closing one stops the wait for what hasn't come.
CREATE TABLE purchase_orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    number text NOT NULL UNIQUE,
    order_date date NOT NULL,
    supplier_id bigint NOT NULL REFERENCES suppliers,
    supplier_code text NOT NULL,
    supplier_name text NOT NULL,
    address1 text NOT NULL,
    address2 text NOT NULL,
    attention text NOT NULL,
    remarks text NOT NULL,
    rate numeric NOT NULL,
    before_tax numeric NOT NULL,
    tax numeric NOT NULL,
    total numeric NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES users,
    closed_at timestamptz,
    closed_by bigint REFERENCES users,
    close_reason text NOT NULL DEFAULT '',
    CHECK (total = before_tax + tax)
);
CREATE INDEX ON purchase_orders (supplier_id);

CREATE TABLE purchase_order_lines (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id bigint NOT NULL REFERENCES purchase_orders,
    line integer NOT NULL,
    product_id bigint REFERENCES products,
    code text NOT NULL,
    part_no text NOT NULL,
    detail text NOT NULL,
    unit text NOT NULL,
    qty numeric NOT NULL CHECK (qty > 0),
    price numeric NOT NULL,
    discounts numeric[] NOT NULL,
    amount numeric NOT NULL,
    UNIQUE (order_id, line)
);
CREATE INDEX ON purchase_order_lines (product_id);

-- Suppliers' bills. Like sales they are only canceled, never edited. `number` is the supplier's own,
-- and suppliers do reuse numbers, so it isn't unique. Returns have negative quantities and amounts.
CREATE TABLE purchases (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    number text NOT NULL CHECK (number <> ''),
    is_return boolean NOT NULL,
    vat boolean NOT NULL,
    bill_date date NOT NULL,
    due_date date NOT NULL,
    includes_vat boolean NOT NULL,
    cash boolean NOT NULL,
    supplier_id bigint NOT NULL REFERENCES suppliers,
    supplier_code text NOT NULL,
    supplier_name text NOT NULL,
    address1 text NOT NULL,
    address2 text NOT NULL,
    tax_id text NOT NULL,
    branch text NOT NULL,
    term_days integer NOT NULL,
    cutoff_day integer,
    reference text NOT NULL,
    remarks text NOT NULL,
    deduct numeric NOT NULL CHECK (deduct >= 0),
    rate numeric NOT NULL,
    before_tax numeric NOT NULL,
    tax numeric NOT NULL,
    total numeric NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES users,
    canceled_at timestamptz,
    canceled_by bigint REFERENCES users,
    cancel_reason text NOT NULL DEFAULT '',
    CHECK (total = before_tax + tax)
);
CREATE INDEX ON purchases (bill_date);
CREATE INDEX ON purchases (supplier_id, number);

-- A line without a product is a lump sum or free text. It moves no stock.
CREATE TABLE purchase_lines (
    purchase_id bigint NOT NULL REFERENCES purchases,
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
    PRIMARY KEY (purchase_id, line)
);
CREATE INDEX ON purchase_lines (product_id);

-- Which order a delivery belongs to. One bill line can fill several orders.
CREATE TABLE order_receipts (
    order_line_id bigint NOT NULL REFERENCES purchase_order_lines,
    purchase_id bigint NOT NULL REFERENCES purchases,
    qty numeric NOT NULL CHECK (qty > 0)
);
CREATE INDEX ON order_receipts (order_line_id);
CREATE INDEX ON order_receipts (purchase_id);

CREATE VIEW order_progress AS
SELECT l.*, coalesce((SELECT sum(r.qty) FROM order_receipts r JOIN purchases p ON p.id = r.purchase_id
                      WHERE r.order_line_id = l.id AND p.canceled_at IS NULL), 0) AS received
FROM purchase_order_lines l;

-- Counting the shelf sets the stock; the difference is kept, which KAcc never did.
CREATE TABLE stock_counts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id bigint NOT NULL REFERENCES products,
    vat boolean NOT NULL,
    count_date date NOT NULL,
    counted numeric NOT NULL CHECK (counted >= 0),
    difference numeric NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES users
);
CREATE INDEX ON stock_counts (product_id);

-- KAcc's rule (BUSINESS_RULES.md S): VAT bills move the VAT stock, the others the non-VAT stock.
-- Stock is always added up from the bills, so it can't drift away from them.
CREATE VIEW stock_moves AS
SELECT l.product_id, s.vat, s.bill_date AS day, 'sale' AS kind, s.id AS doc_id, s.number, s.customer_name AS party,
       -l.qty AS qty, s.created_at AS at
FROM sale_lines l JOIN sales s ON s.id = l.sale_id WHERE l.product_id IS NOT NULL AND s.canceled_at IS NULL
UNION ALL
SELECT l.product_id, p.vat, p.bill_date, 'purchase', p.id, p.number, p.supplier_name, l.qty, p.created_at
FROM purchase_lines l JOIN purchases p ON p.id = l.purchase_id WHERE l.product_id IS NOT NULL AND p.canceled_at IS NULL
UNION ALL
SELECT product_id, vat, count_date, 'count', id, '', reason, difference, created_at FROM stock_counts;

CREATE FUNCTION on_hand(product bigint, vat_stock boolean) RETURNS numeric STABLE LANGUAGE sql AS $$
    SELECT CASE WHEN vat_stock THEN opening_vat ELSE opening_nonvat END
           + coalesce((SELECT sum(qty) FROM stock_moves WHERE product_id = product AND vat = vat_stock), 0)
    FROM products WHERE id = product
$$;
