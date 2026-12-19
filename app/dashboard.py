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
        st.markdown(
            """
            <div class="sidebar-brand">
                <div class="sidebar-brand-mark">H</div>
                <div>
                    <div class="sidebar-brand-title">HAICK26</div>
                    <div class="sidebar-brand-subtitle">GSM Analytics</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption("Spatio-temporal dashboard")
        st.markdown("#### Explore")
        selected_page = st.radio(
            "Dashboard pages",
            options=tuple(PAGES),
            key="sidebar-navigation",
            label_visibility="collapsed",
        )
        missing_aggregates = get_missing_aggregate_files()
        if missing_aggregates:
            st.markdown("#### Data status")
            st.warning(
                "Some prepared datasets are missing. Data pages will report "
                "load errors until they are restored."
            )

    try:
        PAGES[selected_page]()
    except DashboardDataError as exc:
        st.error(f"Dashboard data could not be loaded: {exc}")


if __name__ == "__main__":
    main()
