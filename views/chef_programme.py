"""Espace CHEF DE PROGRAMME : registres du programme (toutes structures) et gestion de ses agents."""
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.comptes import user_management
from core.registres import read_only_registers
from core.ui import page_header, show_error


def _context():
    _, profile = require_role("chef_programme")
    if not profile.get("program_id"):
        page_header("Mon programme")
        st.error("Aucun programme n'est associé à votre compte. Contactez l'administrateur.")
        st.stop()
    admin = admin_client()
    try:
        program = admin.table("programs").select("id,name,is_active").eq("id", profile["program_id"]).single().execute().data
    except Exception as exc:
        page_header("Mon programme")
        show_error("Chargement du programme impossible.", exc)
        st.stop()
    if not program.get("is_active"):
        page_header(program["name"])
        st.error("Ce programme est désactivé.")
        st.stop()
    return profile, admin, program


def registers_page() -> None:
    profile, admin, program = _context()
    page_header("Registres du programme", f"{program['name']} · toutes structures, lecture seule", "📄")
    try:
        codes = repo.program_register_codes(admin, profile["program_id"])
    except Exception as exc:
        show_error("Chargement des registres impossible.", exc)
        return
    read_only_registers(codes, key="chef_programme", post_filter=True)


def agents_page() -> None:
    profile, _, program = _context()
    page_header("Agents du programme", f"{program['name']} · création, modification et suppression des agents", "👥")
    user_management(profile, program_scope=profile["program_id"])


PAGES = {
    "Mon programme": [
        (registers_page, "Registres", ":material/table_view:"),
        (agents_page, "Agents", ":material/group:"),
    ],
}
