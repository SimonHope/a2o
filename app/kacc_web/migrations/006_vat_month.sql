-- The month whose purchase VAT report a bill goes in. It is the bill's own month, or a later one when the bill
-- came after that month was filed. KAcc keeps it in JOURDATE (BUSINESS_RULES.md W10).
ALTER TABLE purchases ADD vat_month date;
UPDATE purchases SET vat_month = date_trunc('month', bill_date);
ALTER TABLE purchases ALTER vat_month SET NOT NULL,
    ADD CHECK (extract(day FROM vat_month) = 1 AND vat_month >= date_trunc('month', bill_date) AND vat_month <= bill_date + interval '6 months');
