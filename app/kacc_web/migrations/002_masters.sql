-- Accounts made before roles existed belong to whoever set the system up.
ALTER TABLE users ADD role text NOT NULL DEFAULT 'owner'
    CHECK (role IN ('owner', 'accounting', 'office', 'stock', 'sales', 'readonly'));
ALTER TABLE users ALTER role DROP DEFAULT;

-- Who changed what. user_id is empty for commands run on the server.
CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    user_id bigint REFERENCES users,
    entity text NOT NULL,
    entity_id bigint,
    action text NOT NULL,
    changes jsonb NOT NULL
);
CREATE INDEX ON audit_log (entity, entity_id);

-- `version` goes up with every save, so two people can't overwrite each other unnoticed.
-- `from_kacc` marks rows that load_masters manages.
CREATE TABLE categories (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE CHECK (code <> ''),
    name text NOT NULL CHECK (name <> ''),
    active boolean NOT NULL DEFAULT true,
    version integer NOT NULL DEFAULT 1,
    from_kacc boolean NOT NULL DEFAULT false
);

CREATE TABLE products (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE CHECK (code <> ''),
    name text NOT NULL CHECK (name <> ''),
    part_no text NOT NULL DEFAULT '',
    item_group text NOT NULL DEFAULT '',
    short_code text NOT NULL DEFAULT '',
    model text NOT NULL DEFAULT '',
    brand text NOT NULL DEFAULT '',
    vendor text NOT NULL DEFAULT '',
    unit text NOT NULL DEFAULT '',
    category_id bigint REFERENCES categories,
    list_price numeric CHECK (list_price >= 0),
    discount1 numeric NOT NULL DEFAULT 0 CHECK (discount1 BETWEEN -100 AND 100),
    discount2 numeric NOT NULL DEFAULT 0 CHECK (discount2 BETWEEN -100 AND 100),
    discount3 numeric NOT NULL DEFAULT 0 CHECK (discount3 BETWEEN -100 AND 100),
    discount4 numeric NOT NULL DEFAULT 0 CHECK (discount4 BETWEEN -100 AND 100),
    discount5 numeric NOT NULL DEFAULT 0 CHECK (discount5 BETWEEN -100 AND 100),
    cost numeric CHECK (cost >= 0),
    remarks text NOT NULL DEFAULT '',
    active boolean NOT NULL DEFAULT true,
    version integer NOT NULL DEFAULT 1,
    from_kacc boolean NOT NULL DEFAULT false
);

CREATE TABLE customers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE CHECK (code <> ''),
    name text NOT NULL CHECK (name <> ''),
    vat boolean NOT NULL DEFAULT false,
    tax_id text NOT NULL DEFAULT '' CHECK (tax_id ~ '^(\d{13})?$'),
    branch text NOT NULL DEFAULT '' CHECK (branch ~ '^(\d{5})?$'),
    address1 text NOT NULL DEFAULT '',
    address2 text NOT NULL DEFAULT '',
    phone text NOT NULL DEFAULT '',
    mobile text NOT NULL DEFAULT '',
    fax text NOT NULL DEFAULT '',
    contact text NOT NULL DEFAULT '',
    email text NOT NULL DEFAULT '',
    term_days integer NOT NULL DEFAULT 0 CHECK (term_days >= 0),
    remarks text NOT NULL DEFAULT '',
    active boolean NOT NULL DEFAULT true,
    version integer NOT NULL DEFAULT 1,
    from_kacc boolean NOT NULL DEFAULT false
);
CREATE TABLE suppliers (LIKE customers INCLUDING ALL);
