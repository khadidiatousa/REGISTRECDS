"""Espace CHEF DE STRUCTURE : consultation de tous les registres de son poste ou centre de santé."""
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.registres import read_only_registers
from core.ui import page_header, show_error
from register_definitions import REGISTERS

_, profile = require_role("chef_poste")

if not profile.get("post_id"):
    page_header("Supervision de la structure")
    st.error("Aucune structure de santé n'est associée à votre compte. Contactez l'administrateur.")
    st.stop()

try:
    post = admin_client().table("posts").select("id,name,type,is_active").eq("id", profile["post_id"]).single().execute().data
except Exception as exc:
    page_header("Supervision de la structure")
    show_error("Chargement de la structure impossible.", exc)
    st.stop()

page_header("Supervision de la structure", f"{repo.facility_label(post)} · consultation en lecture seule, tous programmes")
if not post.get("is_active"):
    st.error("Cette structure de santé est désactivée.")
    st.stop()

read_only_registers(list(REGISTERS), key="chef_poste", post_id=profile["post_id"])
