"""Composants d'interface communs : en-têtes, barre latérale, messages et tableaux."""
import html
import logging
from datetime import datetime

import pandas as pd
import streamlit as st

from core.config import APP_NAME, ROLES

log = logging.getLogger(__name__)

_CSS = """
<style>
  .block-container { padding-top: 2rem; max-width: 1400px; }
  [data-testid="stMetric"] {
      background: var(--secondary-background-color);
      border: 1px solid rgba(15, 118, 110, 0.15);
      border-radius: 0.6rem;
      padding: 0.8rem 1rem;
  }
  .rs-header h1 { margin-bottom: 0.1rem; }
  .rs-header p { color: #5b6b73; margin-top: 0; }
  .rs-user { line-height: 1.35; }
  .rs-user .name { font-weight: 600; }
  .rs-user .role { font-size: 0.85rem; color: #0f766e; }
  .rs-footer { color: #8a979d; font-size: 0.75rem; text-align: center; margin-top: 3rem; }
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str | None = None) -> None:
    st.markdown(f'<div class="rs-header"><h1>{html.escape(title)}</h1></div>', unsafe_allow_html=True)
    if subtitle:
        st.caption(subtitle)


def sidebar_user(profile: dict, on_logout) -> None:
    with st.sidebar:
        st.markdown(f"### {APP_NAME}")
        name = html.escape(profile.get("display_name") or "Utilisateur")
        role = ROLES.get(profile.get("role"), "Rôle inconnu")
        st.markdown(
            f'<div class="rs-user"><div class="name">👤 {name}</div><div class="role">{role}</div></div>',
            unsafe_allow_html=True,
        )
        st.button("Se déconnecter", on_click=on_logout, icon=":material/logout:", width="stretch")
        st.divider()


def flash(message: str) -> None:
    """Message de confirmation affiché après le prochain rechargement de page."""
    st.session_state["_flash"] = message


def show_flash() -> None:
    message = st.session_state.pop("_flash", None)
    if message:
        st.toast(message, icon="✅")


def show_error(message: str, exc: Exception | None = None) -> None:
    """Affiche un message clair à l'utilisateur ; le détail technique reste replié."""
    st.error(message)
    if exc is not None:
        log.exception(message)
        with st.expander("Détails techniques"):
            st.code(str(exc))


def format_datetime(value) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(value)


def format_date(value) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value)).strftime("%d/%m/%Y")
    except ValueError:
        return str(value)


def table(rows: list[dict] | pd.DataFrame, **kwargs) -> None:
    frame = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    st.dataframe(frame, width="stretch", hide_index=True, **kwargs)


def csv_download(frame: pd.DataFrame, file_name: str, key: str | None = None) -> None:
    st.download_button(
        "Exporter en CSV",
        frame.to_csv(index=False, sep=";").encode("utf-8-sig"),
        file_name=file_name,
        mime="text/csv",
        icon=":material/download:",
        key=key,
    )


def footer() -> None:
    st.markdown(
        f'<div class="rs-footer">{APP_NAME} · Données de santé confidentielles — usage strictement professionnel</div>',
        unsafe_allow_html=True,
    )
