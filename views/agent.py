"""Espace AGENT DE PROGRAMME : saisie, modification et suppression des fiches de son poste."""
import streamlit as st

from core.auth import admin_client, require_role
from core.registres import agent_workspace
from core.ui import page_header

client, profile = require_role("agent_programme")

if not profile.get("post_id") or not profile.get("program_id"):
    page_header("Saisie des registres")
    st.error("Votre compte doit être associé à un poste de santé et à un programme. Contactez l'administrateur.")
    st.stop()

try:
    admin = admin_client()
    post = admin.table("posts").select("name,is_active").eq("id", profile["post_id"]).single().execute().data
    program = admin.table("programs").select("name,is_active").eq("id", profile["program_id"]).single().execute().data
except Exception:
    post, program = None, None

page_header(
    "Saisie des registres",
    f"Poste : {(post or {}).get('name', '—')} · Programme : {(program or {}).get('name', '—')}",
)
if not post or not post.get("is_active") or not program or not program.get("is_active"):
    st.error("Votre poste ou votre programme est désactivé. La saisie est suspendue.")
    st.stop()

agent_workspace(client, profile)
