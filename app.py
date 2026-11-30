"""Point d'entrée Streamlit : connexion puis routage vers l'espace correspondant au rôle."""
import logging

import streamlit as st

from core.auth import change_own_password, get_client, is_authenticated, load_profile, login, logout
from core.config import APP_ICON, APP_NAME, MIN_PASSWORD_LENGTH
from core.ui import flash, footer, inject_css, show_error, show_flash, sidebar_user

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")

st.set_page_config(page_title=APP_NAME, page_icon=APP_ICON, layout="wide")
inject_css()

# Espace par rôle : chaque utilisateur ne voit que la page qui lui est destinée.
ROLE_PAGES = {
    "admin": ("views/admin.py", "Administration", ":material/admin_panel_settings:"),
    "chef_programme": ("views/chef_programme.py", "Suivi du programme", ":material/monitoring:"),
    "chef_poste": ("views/chef_poste.py", "Supervision de la structure", ":material/local_hospital:"),
    "agent_programme": ("views/agent.py", "Saisie des registres", ":material/edit_note:"),
}


def login_page() -> None:
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.markdown(f"<h1 style='text-align:center'>{APP_ICON}</h1>", unsafe_allow_html=True)
        st.markdown(f"<h2 style='text-align:center'>{APP_NAME}</h2>", unsafe_allow_html=True)
        st.caption("Plateforme de gestion et de suivi des registres des postes et centres de santé.")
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


def password_change_page() -> None:
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.markdown("<h2 style='text-align:center'>Nouveau mot de passe</h2>", unsafe_allow_html=True)
        st.info(
            "Pour des raisons de sécurité, vous devez remplacer le mot de passe provisoire "
            "fourni par l'administrateur avant d'accéder à l'application."
        )
        with st.form("password_change_form"):
            new = st.text_input(
                f"Nouveau mot de passe ({MIN_PASSWORD_LENGTH} caractères minimum)",
                type="password", autocomplete="new-password",
            )
            confirm = st.text_input("Confirmer le nouveau mot de passe", type="password", autocomplete="new-password")
            submitted = st.form_submit_button("Enregistrer le mot de passe", type="primary", width="stretch")
        if submitted:
            if len(new) < MIN_PASSWORD_LENGTH:
                st.error(f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères.")
            elif new != confirm:
                st.error("Les deux mots de passe ne correspondent pas.")
            else:
                try:
                    change_own_password(new)
                except Exception as exc:
                    show_error("Changement impossible. Choisissez un mot de passe différent du mot de passe provisoire.", exc)
                else:
                    flash("Mot de passe mis à jour.")
                    st.rerun()
        st.button("Se déconnecter", on_click=logout, width="stretch")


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

if profile.get("must_change_password"):
    st.navigation(
        [st.Page(password_change_page, title="Nouveau mot de passe", icon=":material/password:")], position="hidden"
    ).run()
    st.stop()

sidebar_user(profile, logout)
show_flash()

path, title, icon = ROLE_PAGES[role]
page = st.Page(path, title=title, icon=icon, default=True)
st.navigation([page], position="hidden").run()
footer()
