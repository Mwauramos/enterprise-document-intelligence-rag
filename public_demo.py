"""Free-hosting entry point. Build a new vault only from the pinned archive."""
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

import streamlit as st

from deployment.fixed_demo import acquire, build_vault


@st.cache_resource(show_spinner="Opening verified public-domain sources…")
def public_vault():
    area = TemporaryDirectory(prefix="zenik-public-archive-")
    try:
        root = Path(area.name)
        acquire(root / "assets")
        build_vault(root / "assets", root / "vault")
    except Exception:
        area.cleanup()
        raise
    return area


for name in list(os.environ):
    if name.startswith(("RAG_PROVIDER_", "RAG_ADMIN_", "RAG_READ_", "RAG_CROSS_")):
        os.environ.pop(name)
os.environ.update(RAG_DEMO="1", RAG_UI_UPLOAD="0")
os.environ["RAG_ROOT"] = str(Path(public_vault().name) / "vault")
runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
