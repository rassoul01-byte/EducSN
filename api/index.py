import sys
import os

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
backend_dir = os.path.join(parent_dir, "backend")

if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Handle Vercel serverless environment database initialization
if os.environ.get("VERCEL"):
    os.environ["DATABASE_URL"] = "sqlite:////tmp/educsn.db"
    try:
        import seed_educsn
        if not os.path.exists("/tmp/educsn.db"):
            seed_educsn.seed_db()
    except Exception as e:
        print("Vercel Auto-seed log:", e)

from main import app
