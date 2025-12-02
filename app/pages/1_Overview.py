# pages/1_Overview.py — single entry for the Overview page
import streamlit as st

# Make set_page_config idempotent (Streamlit re-runs scripts)
if not getattr(st, "_aaa_set_page_config_patched", False):
    _orig_spc = st.set_page_config
    def _aaa_safe_set_page_config(*args, **kwargs):
        if st.session_state.get("_aaa_page_config_done"):
            return
        st.session_state["_aaa_page_config_done"] = True
        return _orig_spc(*args, **kwargs)
    st.set_page_config = _aaa_safe_set_page_config  # type: ignore
    st._aaa_set_page_config_patched = True  # type: ignore

# Configure page once here (ui_main does NOT call set_page_config)
st.set_page_config(page_title="AAA — Overview", layout="wide")

# Optional: safe imports that may patch schema, no-op if absent
try:
    import core.adapt.schema_mapper_safe  # noqa: F401
except Exception:
    pass

# Render the actual UI from the app layer
try:
    from app.ui_main import render_overview
    render_overview()
except Exception as e:
    st.error(f"Failed to render Overview: {e}")
    st.button("Reload", on_click=lambda: st.rerun())
