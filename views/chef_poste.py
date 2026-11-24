"""Espace CHEF DE POSTE : consultation de tous les registres de son poste."""
import streamlit as st

from core.auth import admin_client, require_role
from core.registres import read_only_registers
from core.ui import page_header, show_error
from register_definitions import REGISTERS

_, profile = require_role("chef_poste")

if not profile.get("post_id"):
    page_header("Supervision du poste")
    st.error("Aucun poste de santé n'est associé à votre compte. Contactez l'administrateur.")
    st.stop()

try:
    post = admin_client().table("posts").select("id,name,is_active").eq("id", profile["post_id"]).single().execute().data
except Exception as exc:
    page_header("Supervision du poste")
    show_error("Chargement du poste impossible.", exc)
    st.stop()

page_header("Supervision du poste", f"Poste de santé : {post['name']} · consultation en lecture seule, tous programmes")
if not post.get("is_active"):
    st.error("Ce poste de santé est désactivé.")
    st.stop()

read_only_registers(list(REGISTERS), key="chef_poste", post_id=profile["post_id"])
