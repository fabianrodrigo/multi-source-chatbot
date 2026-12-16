"""Load the sample data through the Knowledge API. Running it again does not create duplicates.

Usage: uv run python scripts/seed.py
"""

import json
import os
import sys
from pathlib import Path

import httpx

API_URL = os.environ.get("KNOWLEDGE_API_URL", "http://localhost:8001")
SOURCES = Path(__file__).resolve().parents[1] / "data" / "sources"
TIMEOUT = 180


def main() -> int:
    with httpx.Client(base_url=API_URL, timeout=TIMEOUT) as client:
        for facts_file in sorted(SOURCES.glob("*.json")):
            source_id = facts_file.stem
            body = json.loads(facts_file.read_text(encoding="utf-8"))
            body["text"] = facts_file.with_suffix(".md").read_text(encoding="utf-8")
            try:
                response = client.put(f"/sources/{source_id}", json=body)
            except httpx.TransportError as error:
                print(f"[FAIL] Cannot reach the Knowledge API at {API_URL}: {error}")
                return 1
            if response.is_error:
                print(f"[FAIL] {source_id}: {response.status_code} {response.text}")
                return 1
            print(f"[OK]   {source_id} {'created' if response.status_code == 201 else 'updated'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
