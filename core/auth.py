"""Clients Supabase, session utilisateur et contrôle des rôles."""
import logging

import streamlit as st
from supabase import Client, create_client

from core.config import ROLES, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL

log = logging.getLogger(__name__)

_SESSION_KEYS = ("tokens", "user_id", "sb_client", "profile")


def _clear_session() -> None:
    for key in _SESSION_KEYS:
        st.session_state.pop(key, None)


def get_client() -> Client:
    """Client Supabase propre à la session navigateur (clé ANON + jeton utilisateur, soumis au RLS)."""
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        st.error("Configuration incomplète : SUPABASE_URL et SUPABASE_ANON_KEY doivent être renseignées dans .env.")
        st.stop()
    if "sb_client" not in st.session_state:
        st.session_state.sb_client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
    client = st.session_state.sb_client

    tokens = st.session_state.get("tokens")
    if tokens:
        try:
            # get_session() rafraîchit automatiquement un jeton expiré ; set_session() n'est
            # nécessaire que si le client a perdu sa session (redémarrage, nouveau client).
            session = client.auth.get_session()
            if session is None:
                client.auth.set_session(tokens["access_token"], tokens["refresh_token"])
                session = client.auth.get_session()
            if session is None:
                raise RuntimeError("session vide")
            # Le jeton de rafraîchissement est à usage unique : on conserve toujours le plus récent.
            st.session_state.tokens = {
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
            }
        except Exception:
            log.info("Session expirée ou invalide, déconnexion.")
            _clear_session()
            st.warning("Votre session a expiré. Veuillez vous reconnecter.")
            st.stop()
    return client


@st.cache_resource(show_spinner=False)
def admin_client() -> Client:
    """Client serveur (clé service_role). Contourne le RLS : usage strictement côté serveur."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise RuntimeError("SUPABASE_URL ou SUPABASE_SERVICE_ROLE_KEY absente du fichier .env")
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def login(email: str, password: str) -> bool:
    client = get_client()
    try:
        result = client.auth.sign_in_with_password({"email": email.strip().lower(), "password": password})
    except Exception:
        log.info("Échec de connexion pour un compte.")
        return False
    st.session_state.user_id = result.user.id
    st.session_state.tokens = {
        "access_token": result.session.access_token,
        "refresh_token": result.session.refresh_token,
    }
    return True


def logout() -> None:
    client = st.session_state.get("sb_client")
    if client is not None:
        try:
            client.auth.sign_out()
        except Exception:
            pass
    _clear_session()


def is_authenticated() -> bool:
    return bool(st.session_state.get("user_id"))


def load_profile(client: Client) -> dict | None:
    """Charge le profil de l'utilisateur connecté et le mémorise pour l'exécution courante."""
    uid = st.session_state.get("user_id")
    if not uid:
        return None
    try:
        profile = (
            client.table("profiles")
            .select("id,display_name,role,post_id,program_id,is_active,must_change_password")
            .eq("id", uid)
            .single()
            .execute()
            .data
        )
    except Exception:
        profile = None
    st.session_state.profile = profile
    return profile


def require_role(*allowed_roles: str) -> tuple[Client, dict]:
    """Vérifie, côté serveur, que l'utilisateur connecté possède l'un des rôles autorisés."""
    client = get_client()
    profile = st.session_state.get("profile") or load_profile(client)
    if not profile or not profile.get("is_active"):
        st.error("Profil absent ou désactivé. Contactez l'administrateur.")
        st.stop()
    if profile.get("role") not in allowed_roles or profile.get("role") not in ROLES:
        st.error("Vous n'êtes pas autorisé à accéder à cet espace.")
        st.stop()
    return client, profile


def change_own_password(new_password: str) -> None:
    """Change le mot de passe de l'utilisateur connecté puis lève l'obligation de changement."""
    client = get_client()
    client.auth.update_user({"password": new_password})
    session = client.auth.get_session()
    if session is not None:
        st.session_state.tokens = {
            "access_token": session.access_token,
            "refresh_token": session.refresh_token,
        }
    # La table profiles n'est pas modifiable par les utilisateurs (RLS) : mise à jour côté serveur.
    admin_client().table("profiles").update({"must_change_password": False}).eq(
        "id", st.session_state.user_id
    ).execute()
