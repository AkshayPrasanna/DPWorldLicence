"""Write the API's OpenAPI spec to a file (the frontend generates its TypeScript types from it).

Run from backend/:  python scripts/dump_openapi.py ../frontend/openapi.json
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.main import create_app

out = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
# A throwaway data dir: building the app creates the DB and upload folders.
with tempfile.TemporaryDirectory() as tmp:
    app = create_app(Settings(_env_file=None, data_dir=Path(tmp)))
    out.write_text(json.dumps(app.openapi(), indent=2) + "\n")
print(f"wrote {out}")
