"""Shared page layout and empty-state components."""

import streamlit as st


def apply_global_styles() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            max-width: 1500px;
            padding-top: 2rem;
            padding-bottom: 3rem;
        }
        [data-testid="stSidebar"] {
            border-right: 1px solid #263548;
        }
        .dashboard-description {
            color: #B8C6D6;
            font-size: 1.05rem;
            line-height: 1.6;
            max-width: 900px;
            margin-top: -0.5rem;
            margin-bottom: 1.75rem;
        }
        .dashboard-empty-state {
            background: #131D2B;
            border: 1px solid #263548;
            border-radius: 0.75rem;
            padding: 1.5rem;
        }
        .dashboard-empty-state p {
            color: #B8C6D6;
            margin-bottom: 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, description: str) -> None:
    st.title(title)
    st.markdown(
        f'<p class="dashboard-description">{description}</p>',
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str) -> None:
    with st.container(border=True):
        st.markdown(f"### {title}")
        st.markdown(message)
