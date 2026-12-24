from pathlib import Path
import sys

# Vercel loads this handler from backend/api; make backend/app importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
