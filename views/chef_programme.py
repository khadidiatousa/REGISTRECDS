"""Espace CHEF DE PROGRAMME.

- Consultation des registres du programme dans toutes les structures (postes et centres) ;
- gestion des agents du programme (création, modification, suppression) ;
- approbation des demandes de suppression de fiches.
"""
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.comptes import user_management
from core.registres import REQUEST_STATUS, read_only_registers
from core.ui import flash, format_datetime, page_header, show_error, table
from register_definitions import REGISTERS

_, profile = require_role("chef_programme")

if not profile.get("program_id"):
    page_header("Suivi du programme")
    st.error("Aucun programme n'est associé à votre compte. Contactez l'administrateur.")
    st.stop()

admin = admin_client()
try:
    program = admin.table("programs").select("id,name,is_active").eq("id", profile["program_id"]).single().execute().data
    codes = repo.program_register_codes(admin, profile["program_id"])
    pending = repo.list_deletion_requests(admin, program_id=profile["program_id"], status="pending")
except Exception as exc:
    page_header("Suivi du programme")
    show_error("Chargement du programme impossible.", exc)
    st.stop()

page_header("Suivi du programme", f"Programme : {program['name']}")
if not program.get("is_active"):
    st.error("Ce programme est désactivé.")
    st.stop()

pending_label = f" ({len(pending)})" if pending else ""
tab_registers, tab_users, tab_requests = st.tabs([
    ":material/table_view: Registres",
    ":material/group: Agents du programme",
    f":material/pending_actions: Demandes de suppression{pending_label}",
])

with tab_registers:
    st.caption("Consultation en lecture seule, toutes structures confondues (postes et centres).")
    read_only_registers(codes, key="chef_programme", post_filter=True)

with tab_users:
    user_management(profile, program_scope=profile["program_id"])


def register_label(code: str) -> str:
    return REGISTERS.get(code, {}).get("label", code)


with tab_requests:
    try:
        posts = repo.facility_names(repo.list_posts(admin))
        users = {u["id"]: u.get("display_name") or "" for u in repo.list_profiles(admin)}
    except Exception as exc:
        show_error("Chargement des référentiels impossible.", exc)
        posts, users = {}, {}

    st.subheader("En attente d'approbation")
    if not pending:
        st.info("Aucune demande de suppression en attente.")
    for request in pending:
        with st.container(border=True):
            c1, c2 = st.columns([3, 2])
            c1.markdown(
                f"**{register_label(request['register_code'])}** — {request.get('record_summary') or request['record_id'][:8]}"
            )
            c1.caption(
                f"Structure : {posts.get(request.get('post_id'), '—')} · Demandée par "
                f"{users.get(request.get('requested_by'), '—')} le {format_datetime(request['created_at'])}"
            )
            c1.markdown(f"Motif : {request['reason']}")
            comment = c2.text_input("Commentaire (facultatif)", key=f"comment_{request['id']}")
            b1, b2 = c2.columns(2)
            approve = b1.button("Approuver", type="primary", icon=":material/check:", key=f"approve_{request['id']}")
            reject = b2.button("Rejeter", icon=":material/close:", key=f"reject_{request['id']}")
            if approve or reject:
                try:
                    repo.review_deletion_request(admin, request, profile["id"], approve=approve, comment=comment.strip())
                except Exception as exc:
                    show_error("Traitement de la demande impossible.", exc)
                else:
                    flash("Fiche supprimée." if approve else "Demande rejetée.")
                    st.rerun()

    st.subheader("Historique")
    try:
        history = [
            r for r in repo.list_deletion_requests(admin, program_id=profile["program_id"]) if r["status"] != "pending"
        ]
    except Exception as exc:
        show_error("Historique indisponible.", exc)
        history = []
    if not history:
        st.caption("Aucune demande traitée.")
    else:
        table([
            {
                "Traitée le": format_datetime(r.get("reviewed_at")),
                "Décision": REQUEST_STATUS.get(r["status"], r["status"]),
                "Registre": register_label(r["register_code"]),
                "Fiche": r.get("record_summary") or str(r["record_id"])[:8],
                "Structure": posts.get(r.get("post_id"), ""),
                "Demandée par": users.get(r.get("requested_by"), ""),
                "Motif": r["reason"],
                "Commentaire": r.get("review_comment") or "",
            }
            for r in history
        ])
