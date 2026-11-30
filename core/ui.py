"""Composants d'interface communs : style, en-têtes, cartes, barre latérale, messages et tableaux."""
import html
import logging
from datetime import datetime

import pandas as pd
import streamlit as st

from core.config import APP_NAME, ROLES

log = logging.getLogger(__name__)

_CSS = """
<style>
  /* --- Mise en page générale ------------------------------------------------------- */
  .block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1320px; }
  header[data-testid="stHeader"] { background: transparent; }
  [data-testid="stDecoration"] { display: none; }
  h1, h2, h3 { letter-spacing: -0.01em; }

  /* --- En-tête de page ------------------------------------------------------------- */
  .rs-page-head { display: flex; align-items: center; gap: 0.9rem; margin: 0 0 1.2rem 0; }
  .rs-page-icon {
      width: 46px; height: 46px; border-radius: 12px; display: grid; place-items: center;
      background: linear-gradient(135deg, #14b8a6, #0d9488); color: #fff; font-size: 1.4rem;
      box-shadow: 0 6px 16px rgba(13, 148, 136, 0.25);
  }
  .rs-page-title { font-size: 1.55rem; font-weight: 700; color: #0f172a; line-height: 1.2; }
  .rs-page-sub { color: #64748b; font-size: 0.92rem; margin-top: 0.15rem; }

  /* --- Cartes d'indicateurs ---------------------------------------------------------- */
  .rs-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 1rem; margin-bottom: 1.2rem; }
  .rs-kpi {
      background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 1rem 1.1rem;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); display: flex; gap: 0.85rem; align-items: center;
      transition: transform .15s ease, box-shadow .15s ease;
  }
  .rs-kpi:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08); }
  .rs-kpi-icon { width: 42px; height: 42px; border-radius: 10px; display: grid; place-items: center; font-size: 1.25rem; }
  .rs-kpi-value { font-size: 1.6rem; font-weight: 700; color: #0f172a; line-height: 1.1; }
  .rs-kpi-label { font-size: 0.82rem; color: #64748b; }
  .rs-teal   { background: #ccfbf1; color: #0f766e; }
  .rs-blue   { background: #dbeafe; color: #1d4ed8; }
  .rs-violet { background: #ede9fe; color: #6d28d9; }
  .rs-amber  { background: #fef3c7; color: #b45309; }

  /* --- Titres de section ------------------------------------------------------- */
  .rs-section-title { font-weight: 600; font-size: 1.05rem; color: #0f172a; margin-bottom: 0.1rem; }
  .rs-section-desc { color: #64748b; font-size: 0.85rem; margin-bottom: 0.4rem; }

  /* --- Composants Streamlit -------------------------------------------------------- */
  [data-testid="stForm"] { background: #fff; border-radius: 14px; }
  [data-testid="stExpander"] details { background: #fff; border-radius: 12px; }
  .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
      font-weight: 600; transition: transform .1s ease, box-shadow .15s ease;
  }
  .stButton > button:hover, .stFormSubmitButton > button:hover { transform: translateY(-1px); }
  [data-baseweb="tab-list"] { gap: 0.35rem; }
  [data-baseweb="tab"] { border-radius: 999px; padding: 0.35rem 0.95rem; }
  [data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }

  /* --- Barre latérale -------------------------------------------------------------- */
  .rs-user-card {
      display: flex; gap: 0.7rem; align-items: center; padding: 0.75rem; border-radius: 12px;
      background: rgba(255, 255, 255, 0.06); margin: 0.3rem 0 0.6rem 0;
  }
  .rs-avatar {
      width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; font-weight: 700;
      background: linear-gradient(135deg, #2dd4bf, #0d9488); color: #fff; flex-shrink: 0;
  }
  .rs-user-name { font-weight: 600; color: #f1f5f9; font-size: 0.92rem; }
  .rs-user-role { font-size: 0.78rem; color: #5eead4; }

  /* --- Connexion ------------------------------------------------------------------- */
  .rs-login-hero {
      border-radius: 18px; padding: 2.2rem 2.2rem; color: #fff; min-height: 340px;
      background: radial-gradient(circle at 20% 20%, #2dd4bf 0%, #0d9488 45%, #134e4a 100%);
      box-shadow: 0 20px 40px rgba(13, 148, 136, 0.25);
  }
  .rs-login-hero h1 { color: #fff; font-size: 2rem; margin: 0.6rem 0 0.4rem 0; }
  .rs-login-hero p { color: #ccfbf1; font-size: 0.98rem; }
  .rs-login-hero ul { padding-left: 1.1rem; color: #f0fdfa; line-height: 1.9; margin-top: 1.2rem; }
  .rs-login-logo { font-size: 2.6rem; }
  .rs-login-title { font-size: 1.4rem; font-weight: 700; color: #0f172a; margin-top: 1.5rem; }
  .rs-login-sub { color: #64748b; font-size: 0.9rem; margin-bottom: 0.8rem; }

  .rs-footer { color: #94a3b8; font-size: 0.75rem; text-align: center; margin-top: 3rem; }

  @media (max-width: 640px) {
      .rs-login-hero { min-height: auto; padding: 1.6rem; }
      .rs-page-title { font-size: 1.25rem; }
  }
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str | None = None, icon: str = "🩺") -> None:
    sub = f'<div class="rs-page-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f'<div class="rs-page-head"><div class="rs-page-icon">{icon}</div>'
        f'<div><div class="rs-page-title">{html.escape(title)}</div>{sub}</div></div>',
        unsafe_allow_html=True,
    )


def kpi_cards(items: list[tuple[str, object, str, str]]) -> None:
    """Cartes d'indicateurs : liste de (icône, valeur, libellé, couleur teal|blue|violet|amber)."""
    cards = "".join(
        f'<div class="rs-kpi"><div class="rs-kpi-icon rs-{color}">{icon}</div>'
        f'<div><div class="rs-kpi-value">{html.escape(str(value))}</div>'
        f'<div class="rs-kpi-label">{html.escape(label)}</div></div></div>'
        for icon, value, label, color in items
    )
    st.markdown(f'<div class="rs-kpis">{cards}</div>', unsafe_allow_html=True)


def section_title(title: str, description: str | None = None) -> None:
    st.markdown(f'<div class="rs-section-title">{html.escape(title)}</div>', unsafe_allow_html=True)
    if description:
        st.markdown(f'<div class="rs-section-desc">{html.escape(description)}</div>', unsafe_allow_html=True)


def sidebar_user(profile: dict, on_logout) -> None:
    st.logo(
        "data:image/svg+xml;utf8,"
        "<svg xmlns='http://www.w3.org/2000/svg' width='200' height='40'>"
        "<rect width='34' height='34' x='0' y='3' rx='9' fill='%2314b8a6'/>"
        "<path d='M17 11v18M8 20h18' stroke='white' stroke-width='4' stroke-linecap='round'/>"
        "<text x='44' y='27' font-family='Inter,Arial' font-size='17' font-weight='700' fill='%23f1f5f9'>"
        "Registres Santé</text></svg>",
        size="large",
    )
    name = profile.get("display_name") or "Utilisateur"
    initials = "".join(part[0] for part in name.split()[:2]).upper() or "U"
    role = ROLES.get(profile.get("role"), "Rôle inconnu")
    with st.sidebar:
        st.markdown(
            f'<div class="rs-user-card"><div class="rs-avatar">{html.escape(initials)}</div>'
            f'<div><div class="rs-user-name">{html.escape(name)}</div>'
            f'<div class="rs-user-role">{html.escape(role)}</div></div></div>',
            unsafe_allow_html=True,
        )
        st.button("Se déconnecter", on_click=on_logout, icon=":material/logout:", width="stretch")


def flash(message: str) -> None:
    """Message de confirmation affiché après le prochain rechargement de page."""
    st.session_state["_flash"] = message


def show_flash() -> None:
    message = st.session_state.pop("_flash", None)
    if message:
        st.toast(message, icon="✅")


def show_error(message: str, exc: Exception | None = None) -> None:
    """Affiche un message clair à l'utilisateur ; le détail technique reste replié."""
    st.error(message, icon=":material/error:")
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
