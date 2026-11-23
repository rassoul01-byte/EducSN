"""
Vercel serverless entry point.

Configuration comes from the Vercel project's environment variables
(DATABASE_URL = Supabase pooled connection string, EDUCSN_SECRET_KEY, ...).
Data must never be stored on the function's local disk.
"""
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
backend_dir = os.path.join(parent_dir, "backend")

if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

if os.environ.get("VERCEL") and not os.environ.get("DATABASE_URL", "").startswith(("postgres://", "postgresql")):
    raise RuntimeError("DATABASE_URL (Supabase PostgreSQL) doit être défini dans les variables d'environnement Vercel.")

# The production deployment must run in production mode: it hides the API docs, sends HSTS and
# refuses the development simulators. A forgotten variable must not silently weaken it.
if os.environ.get("VERCEL_ENV") == "production" and os.environ.get("EDUCSN_ENV", "").lower() != "production":
    raise RuntimeError("EDUCSN_ENV=production doit être défini pour le déploiement de production Vercel.")

from main import app, startup  # noqa: E402

# ASGI lifespan events are not guaranteed on Vercel: run migrations and the
# super-admin bootstrap once per cold start (serialised by an advisory lock).
startup()
