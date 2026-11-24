"""Point d'entrée Streamlit : connexion puis routage vers l'espace correspondant au rôle."""
import logging

import streamlit as st

from core.auth import get_client, is_authenticated, load_profile, login, logout
from core.config import APP_ICON, APP_NAME
from core.ui import footer, inject_css, show_flash, sidebar_user

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")

st.set_page_config(page_title=APP_NAME, page_icon=APP_ICON, layout="wide")
inject_css()

# Espace par rôle : chaque utilisateur ne voit que la page qui lui est destinée.
ROLE_PAGES = {
    "admin": ("views/admin.py", "Administration", ":material/admin_panel_settings:"),
    "chef_programme": ("views/chef_programme.py", "Suivi du programme", ":material/monitoring:"),
    "chef_poste": ("views/chef_poste.py", "Supervision du poste", ":material/local_hospital:"),
    "agent_programme": ("views/agent.py", "Saisie des registres", ":material/edit_note:"),
}


def login_page() -> None:
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.markdown(f"<h1 style='text-align:center'>{APP_ICON}</h1>", unsafe_allow_html=True)
        st.markdown(f"<h2 style='text-align:center'>{APP_NAME}</h2>", unsafe_allow_html=True)
        st.caption("Plateforme de gestion et de suivi des registres des postes de santé.")
        with st.form("login_form"):
            email = st.text_input("Adresse e-mail", autocomplete="email")
            password = st.text_input("Mot de passe", type="password", autocomplete="current-password")
            submitted = st.form_submit_button("Se connecter", type="primary", width="stretch")
        if submitted:
            if not email.strip() or not password:
                st.error("Renseignez votre adresse e-mail et votre mot de passe.")
            elif login(email, password):
                st.rerun()
            else:
                st.error("Connexion échouée. Vérifiez votre adresse e-mail et votre mot de passe.")
        footer()


def blocked_page(message: str) -> None:
    st.error(message)
    st.button("Se déconnecter", on_click=logout)


get_client()  # Valide la configuration et rafraîchit la session si nécessaire.

if not is_authenticated():
    st.navigation([st.Page(login_page, title="Connexion", icon=":material/login:")], position="hidden").run()
    st.stop()

profile = load_profile(get_client())
if not profile or not profile.get("is_active"):
    blocked_page("Profil absent ou désactivé. Contactez l'administrateur.")
    st.stop()

role = profile.get("role")
if role not in ROLE_PAGES:
    blocked_page("Votre rôle n'est pas reconnu. Contactez l'administrateur.")
    st.stop()

sidebar_user(profile, logout)
show_flash()

path, title, icon = ROLE_PAGES[role]
page = st.Page(path, title=title, icon=icon, default=True)
st.navigation([page], position="hidden").run()
footer()
