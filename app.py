"""Point d'entrée Streamlit : connexion puis navigation dans l'espace correspondant au rôle."""
import logging

import streamlit as st

from core.auth import change_own_password, get_client, is_authenticated, load_profile, login, logout
from core.config import APP_ICON, APP_NAME, MIN_PASSWORD_LENGTH
from core.ui import flash, footer, inject_css, show_error, show_flash, sidebar_user
from views import admin, agent, chef_poste, chef_programme

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")

st.set_page_config(page_title=APP_NAME, page_icon=APP_ICON, layout="wide", initial_sidebar_state="expanded")
inject_css()

# Pages de chaque rôle (regroupées par section dans le menu latéral).
ROLE_PAGES = {
    "admin": admin.PAGES,
    "chef_programme": chef_programme.PAGES,
    "chef_poste": chef_poste.PAGES,
    "agent_programme": agent.PAGES,
}


def _centered():
    _, center, _ = st.columns([0.25, 3, 0.25])
    return center


def login_page() -> None:
    with _centered():
        st.write("")
        hero, form_col = st.columns([1.1, 1], gap="large")
        with hero:
            st.markdown(
                f"""<div class="rs-login-hero">
                <div class="rs-login-logo">{APP_ICON}</div>
                <h1>{APP_NAME}</h1>
                <p>Plateforme de saisie et de suivi des registres des postes et centres de santé.</p>
                <ul>
                  <li>11 registres numériques (CPN, PF, CREN, laboratoire…)</li>
                  <li>Suivi par programme et par structure</li>
                  <li>Accès sécurisé selon votre rôle</li>
                </ul></div>""",
                unsafe_allow_html=True,
            )
        with form_col:
            st.markdown(
                '<div class="rs-login-title">Connexion</div>'
                '<div class="rs-login-sub">Entrez vos identifiants pour accéder à votre espace.</div>',
                unsafe_allow_html=True,
            )
            with st.form("login_form", border=False):
                email = st.text_input("Adresse e-mail", autocomplete="email", placeholder="nom@exemple.sn")
                password = st.text_input("Mot de passe", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Se connecter", type="primary", width="stretch", icon=":material/login:")
            if submitted:
                if not email.strip() or not password:
                    st.error("Renseignez votre adresse e-mail et votre mot de passe.")
                elif login(email, password):
                    st.rerun()
                else:
                    st.error("Connexion échouée. Vérifiez votre adresse e-mail et votre mot de passe.")
            st.caption("Mot de passe oublié ? Contactez votre administrateur ou votre chef de programme.")
        footer()


def password_change_page() -> None:
    _, center, _ = st.columns([1, 1.3, 1])
    with center, st.container(border=True):
        st.markdown(
            '<div class="rs-login-title">🔐 Nouveau mot de passe</div>'
            '<div class="rs-login-sub">Pour votre sécurité, remplacez le mot de passe provisoire '
            "avant d'accéder à l'application.</div>",
            unsafe_allow_html=True,
        )
        with st.form("password_change_form", border=False):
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

sections = {}
first = True
for section, pages in ROLE_PAGES[role].items():
    sections[section] = []
    for func, title, icon in pages:
        sections[section].append(
            st.Page(func, title=title, icon=icon, url_path=f"{role}_{func.__name__}", default=first)
        )
        first = False

navigation = st.navigation(sections, position="sidebar", expanded=True)
sidebar_user(profile, logout)
show_flash()
navigation.run()
footer()
