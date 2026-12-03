"""Write the HTTP API's OpenAPI schema used by the documentation site."""

import json
from pathlib import Path

from app.api.main import create_app
from app.config import Settings

OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "reference" / "openapi.json"


def openapi_schema() -> dict:
    """Build the schema exactly as the running API would serve it.

    Returns:
        OpenAPI document for every authenticated route.
    """

    return create_app(Settings(api_key="unused")).openapi()


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(openapi_schema(), indent=2) + "\n")
    print(f"Wrote {OUTPUT}")
