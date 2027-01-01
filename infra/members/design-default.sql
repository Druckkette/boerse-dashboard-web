-- Match the private default, preserving every existing design choice.
BEGIN;
SET LOCAL lock_timeout='3s';
ALTER TABLE bob.accounts ALTER COLUMN design SET DEFAULT 'product';
COMMIT;
