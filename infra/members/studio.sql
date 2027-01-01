-- Keep previously chosen designs. Use the shared default for new accounts.
BEGIN;
SET LOCAL lock_timeout='3s';
ALTER TABLE bob.accounts DROP CONSTRAINT accounts_design_check,
  ADD CONSTRAINT accounts_design_check CHECK(design IN ('studio','product','journal','classic')),
  ALTER COLUMN design SET DEFAULT 'product';
COMMIT;
