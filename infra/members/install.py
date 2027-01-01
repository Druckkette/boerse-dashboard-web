"""One-time Mac mini provisioning. Never write secrets to the repository or CLI."""
import os
from pathlib import Path
from secrets import token_hex
import subprocess

root = Path.home()/".local/share/dashboard-mini-production/members"
os.umask(0o077)
root.mkdir(exist_ok=True, mode=0o700)
seed = token_hex(32)
params = ""
for role, name in (("access","api"), ("manager","manager")):
    secret = token_hex(32)
    params += "\\set "+name+"_pass "+secret+"\n"
    with (root/(name+".env")).open("x") as file:
        file.write(f"MEMBER_DSN=postgresql://bob_{role}:{secret}@postgres:5432/boerse_cutover\nMEMBER_SEED={seed}\n")
subprocess.run(["docker","exec","-i","dashboard-mini-production-postgres-1","psql","-X","-q",
                "-U","boerse","-d","boerse_cutover"], check=True, text=True,
               input=params+Path(__file__).with_name("install.sql").read_text()
                     + "\n" + Path(__file__).with_name("design-default.sql").read_text())
