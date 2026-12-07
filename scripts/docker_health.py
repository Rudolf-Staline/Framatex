"""Read-only local readiness checks; no real email is sent."""
import os
from pathlib import Path
import sys
import time
from urllib.request import urlopen

def main():
    service = sys.argv[1]
    if service == "ocr":
        return 0 if time.time() - Path("/tmp/framatex-ocr-heartbeat").stat().st_mtime < 900 else 1
    from sqlalchemy import text
    from app.core import engine
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        if service == "email":
            from app.email_service import email_settings
            if not email_settings().worker_enabled:
                return 0
            age = conn.execute(text("SELECT extract(epoch FROM now()-worker_heartbeat_at) FROM email_system_state WHERE id='global'")).scalar()
            return 0 if age is not None and -5 <= age < 600 else 1
    if service == "web":
        with urlopen("http://127.0.0.1:8000/api/health", timeout=5) as response:
            return 0 if response.status == 200 else 1
    return 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
