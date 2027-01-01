"""One-time setup. Never print or replace an existing signing key."""
import os
import subprocess
from pathlib import Path

os.umask(0o077)
dest = Path.home() / ".local/share/dashboard-mini-production/members/webpush.env"
with dest.open("x") as output:
    subprocess.run(["docker", "run", "--rm", "--network", "none", "--entrypoint", "python",
                    "dashboard-shared:base-d4af396910e37e75", "-c", """
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from base64 import urlsafe_b64encode
key=ec.generate_private_key(ec.SECP256R1())
encoded=key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
print("WEBPUSH_PRIVATE_KEY="+urlsafe_b64encode(encoded).decode().rstrip("="))
print("WEBPUSH_SUBJECT=https://fumificate.myds.me")
"""], stdout=output, check=True)
