"""Create a fresh private Docker environment without overwriting existing settings."""
import argparse
import os
from pathlib import Path
import secrets

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", default=".env.docker")
args = parser.parse_args()
path = Path(args.output)
contents = f"""# Local server settings. Never commit this file.
FRAMATEX_PG_PASSWORD={secrets.token_urlsafe(36)}
FRAMATEX_SECRET_KEY={secrets.token_urlsafe(48)}
FRAMATEX_SETUP_SECRET={secrets.token_urlsafe(36)}
FRAMATEX_HOST=framatex.lan
FRAMATEX_LAN_IP=127.0.0.1
FRAMATEX_HTTPS_PORT=443
# Change both together if this subnet conflicts with the company network.
# FRAMATEX_FRONTEND_SUBNET=172.30.90.0/24
# FRAMATEX_PROXY_IP=172.30.90.2
FRAMATEX_OLLAMA_MODEL=qwen2.5:3b
FRAMATEX_OLLAMA_TIMEOUT_SECONDS=60
FRAMATEX_EMAIL_MODE=simulation
FRAMATEX_EMAIL_PROVIDER=smtp
FRAMATEX_EMAIL_AUTOMATION_ENABLED=0
FRAMATEX_EMAIL_WORKER_ENABLED=1
FRAMATEX_EMAIL_FROM_NAME=FRAMATEX
FRAMATEX_EMAIL_FROM_ADDRESS=
FRAMATEX_SMTP_HOST=smtp.gmail.com
FRAMATEX_SMTP_PORT=587
FRAMATEX_SMTP_STARTTLS=1
FRAMATEX_SMTP_USER=
FRAMATEX_SMTP_PASSWORD=
FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS=
FRAMATEX_GMAIL_CLIENT_ID=
FRAMATEX_GMAIL_CLIENT_SECRET=
FRAMATEX_GMAIL_REFRESH_TOKEN=
# Optional local semantic search after pulling bge-m3 and enabling pgvector:
# FRAMATEX_DOCUMENT_EMBEDDINGS_URL=http://ollama:11434
# FRAMATEX_DOCUMENT_EMBEDDINGS_MODEL=bge-m3
"""
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    raise SystemExit("Existing configuration preserved; edit it manually.")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(contents)
print(f"Configuration created: {path}. Set private LAN IP and hostname before deployment.")
