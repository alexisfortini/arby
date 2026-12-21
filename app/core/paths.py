"""Keep local browser tests and optional hosted betas separate from live data."""
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
BETA = os.environ.get("ARBY_PREVIEW_CHANNEL", "")
if BETA and BETA != "rb2":
    raise RuntimeError("Unknown RB preview channel.")


def data_home():
    if BETA:
        # Always below the same media mount, with distinct legacy paths as well.
        return PROJECT / "state" / "previews" / BETA
    if os.environ.get("ARBY_ENV") == "development" and not os.environ.get("K_SERVICE"):
        if os.environ.get("ARBY_LOCAL_HOME") and not os.environ.get("ARBY_STATE_BUCKET"):
            return Path(os.environ["ARBY_LOCAL_HOME"]).resolve()
    return PROJECT


COLLECTION = "arby_preview_rb2" if BETA else "arby_documents"
