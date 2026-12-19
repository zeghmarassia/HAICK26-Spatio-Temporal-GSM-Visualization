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
            background: linear-gradient(180deg, #111C2D 0%, #0B1220 100%);
        }
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.65rem;
        }
        .sidebar-brand {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            padding: 0.25rem 0.15rem 0.35rem;
        }
        .sidebar-brand-mark {
            width: 2.25rem;
            height: 2.25rem;
            display: grid;
            place-items: center;
            border-radius: 0.65rem;
            background: #56B4E9;
            color: #07111F;
            font-size: 1.05rem;
            font-weight: 800;
            box-shadow: 0 8px 22px rgba(86, 180, 233, 0.20);
        }
        .sidebar-brand-title {
            color: #F4F8FC;
            font-size: 1.12rem;
            font-weight: 750;
            letter-spacing: 0.02em;
            line-height: 1.15;
        }
        .sidebar-brand-subtitle {
            color: #94A8BC;
            font-size: 0.82rem;
            margin-top: 0.18rem;
        }
        [data-testid="stSidebar"] h4 {
            color: #8FA5BA;
            font-size: 0.72rem;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            margin: 0.35rem 0.25rem 0.15rem;
        }
        [data-testid="stSidebar"] [role="radiogroup"] {
            gap: 0.28rem;
        }
        [data-testid="stSidebar"] [role="radio"] {
            min-height: 2.55rem;
            padding: 0.55rem 0.7rem;
            border: 1px solid transparent;
            border-radius: 0.65rem;
            transition:
                background-color 180ms ease,
                border-color 180ms ease,
                transform 180ms ease;
        }
        [data-testid="stSidebar"] [role="radio"]:hover {
            background: rgba(86, 180, 233, 0.10);
            border-color: rgba(86, 180, 233, 0.24);
            transform: translateX(3px);
        }
        [data-testid="stSidebar"] [role="radio"][aria-checked="true"] {
            background: rgba(86, 180, 233, 0.16);
            border-color: rgba(86, 180, 233, 0.38);
        }
        [data-testid="stSidebar"] [role="radio"] > label {
            width: 100%;
        }
        [data-testid="stSidebar"] [data-testid="stAlert"] {
            border-radius: 0.65rem;
        }
        @media (prefers-reduced-motion: reduce) {
            [data-testid="stSidebar"] [role="radio"] {
                transition: none;
            }
            [data-testid="stSidebar"] [role="radio"]:hover {
                transform: none;
            }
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
