"""Espace AGENT DE PROGRAMME : saisie, modification et suppression des fiches de sa structure."""
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.registres import agent_workspace
from core.ui import page_header


def entry_page() -> None:
    client, profile = require_role("agent_programme")
    if not profile.get("post_id") or not profile.get("program_id"):
        page_header("Saisie des registres")
        st.error("Votre compte doit être associé à une structure de santé et à un programme. Contactez l'administrateur.")
        st.stop()
    try:
        admin = admin_client()
        post = admin.table("posts").select("name,type,is_active").eq("id", profile["post_id"]).single().execute().data
        program = admin.table("programs").select("name,is_active").eq("id", profile["program_id"]).single().execute().data
    except Exception:
        post, program = None, None
    page_header(
        "Saisie des registres",
        f"{repo.facility_label(post) if post else '—'} · Programme {(program or {}).get('name', '—')}",
        "📝",
    )
    if not post or not post.get("is_active") or not program or not program.get("is_active"):
        st.error("Votre structure ou votre programme est désactivé. La saisie est suspendue.")
        st.stop()
    agent_workspace(client, profile)


PAGES = {
    "Mes registres": [
        (entry_page, "Saisie des registres", ":material/edit_note:"),
    ],
}
