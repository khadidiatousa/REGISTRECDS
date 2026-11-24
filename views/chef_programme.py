"""Espace CHEF DE PROGRAMME : consultation des registres du programme dans tous les postes."""
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.registres import read_only_registers
from core.ui import page_header, show_error

_, profile = require_role("chef_programme")

if not profile.get("program_id"):
    page_header("Suivi du programme")
    st.error("Aucun programme n'est associé à votre compte. Contactez l'administrateur.")
    st.stop()

try:
    admin = admin_client()
    program = admin.table("programs").select("id,name,is_active").eq("id", profile["program_id"]).single().execute().data
    codes = repo.program_register_codes(admin, profile["program_id"])
except Exception as exc:
    page_header("Suivi du programme")
    show_error("Chargement du programme impossible.", exc)
    st.stop()

page_header("Suivi du programme", f"Programme : {program['name']} · consultation en lecture seule, tous postes")
if not program.get("is_active"):
    st.error("Ce programme est désactivé.")
    st.stop()

read_only_registers(codes, key="chef_programme", post_filter=True)
