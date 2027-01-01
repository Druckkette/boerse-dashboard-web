"""Rebuild access after restoring the full dump to a fresh, offline PostgreSQL cluster."""
import argparse
import hashlib
import hmac
import os
from pathlib import Path
import re
from secrets import token_hex
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("container", help="Isolated restore container, not the live instance")
parser.add_argument("output", type=Path, help="New directory for replacement service credentials")
parser.add_argument("--owner", default="boerse")
parser.add_argument("--database", default="boerse_cutover")
args = parser.parse_args()
if args.container == "dashboard-mini-production-postgres-1" or not re.fullmatch(r"[a-z0-9_]+",args.database):
    parser.error("Use a fresh offline cluster")
psql = ["docker","exec","-i",args.container,"psql","-X","-Atq","-v","ON_ERROR_STOP=1",
        "-U",args.owner,"-d",args.database]


def execute(sql):
    return subprocess.run(psql,input=sql,text=True,stdout=subprocess.PIPE,check=True).stdout.splitlines()


if execute("SELECT rolname FROM pg_roles WHERE rolname ~ '^bob_(manager|access|u_)'"):
    raise SystemExit("Member roles already exist. Aborting before making changes.")
accounts = execute("SELECT id FROM bob.accounts ORDER BY id")
if not all(re.fullmatch("[0-9a-f]{32}",uid) for uid in accounts):
    raise SystemExit("Unexpected account identifier")

os.umask(0o077)
args.output.mkdir(mode=0o700)
seed = token_hex(32)
original = Path(__file__).with_name("install.sql").read_text()
commands = ["BEGIN;"]
for role, name in (("access","api"), ("manager","manager")):
    secret = token_hex(32)
    commands.append("\\set "+name+"_pass "+secret)
    with (args.output/(name+".env")).open("x") as file:
        file.write(f"MEMBER_DSN=postgresql://bob_{role}:{secret}@postgres:5432/{args.database}\nMEMBER_SEED={seed}\n")
commands += [
    original[original.index("CREATE ROLE"):original.index("CREATE SCHEMA bob;")],
    original[original.index("REVOKE ALL ON SCHEMA"):original.index("CREATE TABLE bob.accounts")],
    original[original.index("GRANT SELECT, INSERT"):original.index("-- Fundamentals")],
    original[original.index("REVOKE ALL ON FUNCTION"):original.index("COMMIT;")],
    "LOCK TABLE bob.accounts IN ACCESS EXCLUSIVE MODE;",
    "DELETE FROM bob.sessions; DELETE FROM bob.requests; DELETE FROM bob.push_devices;",
    "UPDATE bob.accounts SET token=NULL,token_kind=NULL,expires=NULL;",
]
for uid in accounts:
    ns = "bob_u_" + uid
    password = hmac.new(seed.encode(),uid.encode(),hashlib.sha256).hexdigest()
    commands.append(f"""
        CREATE ROLE {ns} LOGIN PASSWORD '{password}' CONNECTION LIMIT 12;
        ALTER ROLE {ns} SET search_path={ns};
        ALTER ROLE {ns} SET statement_timeout='90s';
        REVOKE ALL ON SCHEMA {ns} FROM PUBLIC;
        GRANT USAGE ON SCHEMA {ns} TO {ns};
        GRANT SELECT ON ALL TABLES IN SCHEMA {ns} TO {ns};
        SELECT format('GRANT INSERT,UPDATE,DELETE ON %I.%I TO %I',schemaname,tablename,schemaname)
            FROM pg_tables WHERE schemaname='{ns}' AND tablename<>'own_fundamentals'
        \\gexec
        GRANT INSERT,DELETE ON {ns}.own_fundamentals TO {ns};
        GRANT INSERT,UPDATE ON {ns}.fundamental_snapshots TO {ns};
    """)
execute("\n".join(commands+["COMMIT;"]))
print(f"Restored permissions for {len(accounts)} accounts. Sessions and pending links invalidated.")
