"""Streamlit entry point for the HAICK26 GSM Analytics Dashboard."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
    
import streamlit as st

from app.components.layout import apply_global_styles
from app.pages import PAGES
from app.utils.data_loader import DashboardDataError, get_missing_aggregate_files


def main() -> None:
    st.set_page_config(
        page_title="HAICK26 | GSM Analytics",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_global_styles()

    with st.sidebar:
        st.markdown("## HAICK26")
        st.caption("Spatio-temporal GSM analytics")
        st.divider()
        selected_page = st.radio(
            "Navigate",
            options=tuple(PAGES),
            label_visibility="collapsed",
        )
        st.divider()
        missing_aggregates = get_missing_aggregate_files()
        if missing_aggregates:
            st.warning(
                "Some prepared datasets are missing. Data pages will report "
                "load errors until they are restored."
            )
        else:
            st.caption("Phase 2 prepared datasets detected.")

    try:
        PAGES[selected_page]()
    except DashboardDataError as exc:
        st.error(f"Dashboard data could not be loaded: {exc}")


if __name__ == "__main__":
    main()
