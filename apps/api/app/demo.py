"""Start the single-instance cloud demo: validate, migrate, seed, serve.

Run with `python -m app.demo` inside the API Docker image. Never loads a local
developer .env or starts inference workers. Use a fresh demo database.
"""

import os
import subprocess
import sys


def main():
    if os.getenv("STYLEAI_DEMO", "").lower() != "true":
        raise SystemExit("The demo entry point requires STYLEAI_DEMO=true")
    if os.getenv("APP_ENV") != "production":
        raise SystemExit("The cloud demo requires APP_ENV=production")
    url = os.environ.get("DATABASE_URL", "")
    if url.startswith("postgresql://"):
        os.environ["DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://", 1)
    elif url.startswith("postgres://"):
        os.environ["DATABASE_URL"] = url.replace("postgres://", "postgresql+psycopg://", 1)

    from app.core.config import settings

    settings.validate()
    port = int(os.getenv("PORT", "8000"))
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    # Regenerates bundled demo media on an ephemeral filesystem; no real user
    # database or uploaded images are copied from the developer's computer.
    subprocess.run([sys.executable, "-m", "app.seed", "demo"], check=True)
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            "--workers",
            "1",
            "--no-proxy-headers",
        ],
    )


if __name__ == "__main__":
    main()
