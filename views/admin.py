"""Espace ADMINISTRATEUR : programmes, postes, comptes, consultation et journal d'audit.

L'administrateur ne crée, ne modifie ni ne supprime de fiches de registre : les suppressions
de fiches sont approuvées par les chefs de programme.
"""
import pandas as pd
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.comptes import delete_zone, records_count, register_label, user_management
from core.config import ROLES
from core.registres import read_only_registers
from core.ui import flash, format_datetime, page_header, show_error, table
from register_definitions import REGISTERS

_, me = require_role("admin")
admin = admin_client()

page_header("Administration", "Gestion des programmes, des postes de santé et des comptes utilisateurs.")


try:
    posts = repo.list_posts(admin)
    programs = repo.list_programs(admin)
    users = repo.list_profiles(admin)
except Exception as exc:
    show_error("Chargement des référentiels impossible. Avez-vous exécuté initialisation.py ?", exc)
    st.stop()

post_names = {p["id"]: p["name"] for p in posts}
program_names = {p["id"]: p["name"] for p in programs}
user_names = {u["id"]: u.get("display_name") or "" for u in users}

tab_overview, tab_programs, tab_posts, tab_users, tab_registers, tab_audit = st.tabs([
    ":material/dashboard: Vue d'ensemble",
    ":material/category: Programmes",
    ":material/local_hospital: Postes de santé",
    ":material/group: Utilisateurs",
    ":material/table_view: Registres",
    ":material/history: Journal d'audit",
])

# --- Vue d'ensemble -----------------------------------------------------------------------
with tab_overview:
    cols = st.columns(4)
    cols[0].metric("Programmes actifs", sum(1 for p in programs if p["is_active"]))
    cols[1].metric("Postes actifs", sum(1 for p in posts if p["is_active"]))
    cols[2].metric("Comptes actifs", sum(1 for u in users if u["is_active"]))
    try:
        counts = {code: repo.count_records(admin, code) for code in REGISTERS}
        cols[3].metric("Fiches enregistrées", sum(counts.values()))
        st.subheader("Fiches par registre")
        frame = pd.DataFrame(
            [{"Registre": register_label(c), "Fiches": n} for c, n in counts.items()]
        ).sort_values("Fiches", ascending=False)
        st.bar_chart(frame, x="Registre", y="Fiches", horizontal=True, height=380)
    except Exception as exc:
        show_error("Statistiques des registres indisponibles.", exc)
    st.subheader("Comptes par rôle")
    table([
        {"Rôle": label, "Comptes": sum(1 for u in users if u.get("role") == code)}
        for code, label in ROLES.items()
    ])

# --- Programmes ---------------------------------------------------------------------------
with tab_programs:
    with st.expander("Créer un programme", icon=":material/add:", expanded=not programs):
        with st.form("admin_create_program", clear_on_submit=True):
            name = st.text_input("Nom du programme *")
            codes = st.multiselect("Registres rattachés *", list(REGISTERS), format_func=register_label)
            submitted = st.form_submit_button("Créer le programme", type="primary")
        if submitted:
            if not name.strip() or not codes:
                st.error("Indiquez un nom et au moins un registre.")
            else:
                try:
                    created = admin.table("programs").insert({"name": name.strip(), "is_active": True}).execute().data[0]
                    repo.set_program_registers(admin, created["id"], codes)
                    flash("Programme créé.")
                    st.rerun()
                except Exception as exc:
                    show_error("Création du programme impossible (nom déjà utilisé ?).", exc)

    if not programs:
        st.info("Aucun programme pour le moment.")
    else:
        table([
            {
                "Programme": p["name"],
                "Statut": "Actif" if p["is_active"] else "Inactif",
                "Registres": ", ".join(register_label(c) for c in repo.program_register_codes(admin, p["id"])),
                "Créé le": format_datetime(p["created_at"]),
            }
            for p in programs
        ])
        st.subheader("Modifier un programme")
        program_id = st.selectbox("Programme", list(program_names), format_func=program_names.get, key="program_choice")
        chosen = next(p for p in programs if p["id"] == program_id)
        with st.form(f"admin_edit_program_{program_id}"):
            new_name = st.text_input("Nom *", value=chosen["name"])
            new_codes = st.multiselect(
                "Registres du programme *", list(REGISTERS),
                default=repo.program_register_codes(admin, program_id), format_func=register_label,
            )
            active = st.toggle("Programme actif", value=bool(chosen["is_active"]))
            save = st.form_submit_button("Enregistrer", type="primary")
        if save:
            if not new_name.strip() or not new_codes:
                st.error("Le nom et au moins un registre sont obligatoires.")
            else:
                try:
                    admin.table("programs").update({"name": new_name.strip(), "is_active": active}).eq("id", program_id).execute()
                    repo.set_program_registers(admin, program_id, new_codes)
                    flash("Programme mis à jour.")
                    st.rerun()
                except Exception as exc:
                    show_error("Mise à jour du programme impossible.", exc)

        linked_users = sum(1 for u in users if u.get("program_id") == program_id)
        delete_zone(
            f"del_program_{program_id}", "ce programme",
            [f"{linked_users} compte(s) rattaché(s)"] if linked_users else [],
            lambda: admin.table("programs").delete().eq("id", program_id).execute(),
        )

# --- Postes de santé ----------------------------------------------------------------------
with tab_posts:
    with st.expander("Créer un poste de santé", icon=":material/add:", expanded=not posts):
        with st.form("admin_create_post", clear_on_submit=True):
            c1, c2 = st.columns(2)
            post_name = c1.text_input("Nom du poste *")
            district = c2.text_input("District sanitaire")
            address = st.text_area("Adresse", height=80)
            submitted = st.form_submit_button("Créer le poste", type="primary")
        if submitted:
            if not post_name.strip():
                st.error("Le nom du poste est obligatoire.")
            else:
                try:
                    admin.table("posts").insert({
                        "name": post_name.strip(), "district": district.strip(),
                        "address": address.strip(), "is_active": True,
                    }).execute()
                    flash("Poste de santé créé.")
                    st.rerun()
                except Exception as exc:
                    show_error("Création du poste impossible (nom déjà utilisé ?).", exc)

    if not posts:
        st.info("Aucun poste de santé pour le moment.")
    else:
        table([
            {
                "Poste": p["name"], "District": p.get("district") or "", "Adresse": p.get("address") or "",
                "Statut": "Actif" if p["is_active"] else "Inactif", "Créé le": format_datetime(p["created_at"]),
            }
            for p in posts
        ])
        st.subheader("Modifier un poste")
        post_id = st.selectbox("Poste", list(post_names), format_func=post_names.get, key="post_choice")
        chosen = next(p for p in posts if p["id"] == post_id)
        with st.form(f"admin_edit_post_{post_id}"):
            c1, c2 = st.columns(2)
            new_name = c1.text_input("Nom du poste *", value=chosen.get("name") or "")
            new_district = c2.text_input("District", value=chosen.get("district") or "")
            new_address = st.text_area("Adresse", value=chosen.get("address") or "", height=80)
            active = st.toggle("Poste actif", value=bool(chosen.get("is_active", True)))
            save = st.form_submit_button("Enregistrer", type="primary")
        if save:
            if not new_name.strip():
                st.error("Le nom du poste est obligatoire.")
            else:
                try:
                    admin.table("posts").update({
                        "name": new_name.strip(), "district": new_district.strip(),
                        "address": new_address.strip(), "is_active": active,
                    }).eq("id", post_id).execute()
                    flash("Poste mis à jour.")
                    st.rerun()
                except Exception as exc:
                    show_error("Modification du poste impossible.", exc)

        blockers = []
        linked_users = sum(1 for u in users if u.get("post_id") == post_id)
        if linked_users:
            blockers.append(f"{linked_users} compte(s) affecté(s)")
        try:
            n_records = records_count("post_id", post_id)
        except Exception:
            n_records = 0
        if n_records:
            blockers.append(f"{n_records} fiche(s) de registre enregistrée(s)")
        delete_zone(
            f"del_post_{post_id}", "ce poste", blockers,
            lambda: admin.table("posts").delete().eq("id", post_id).execute(),
        )


# --- Utilisateurs -------------------------------------------------------------------------
with tab_users:
    user_management(me)

# --- Registres (lecture seule) ------------------------------------------------------------
with tab_registers:
    st.caption("Consultation en lecture seule : l'administrateur ne crée, ne modifie ni ne supprime de fiches.")
    read_only_registers(list(REGISTERS), key="admin_registers", post_filter=True)

# --- Journal d'audit ----------------------------------------------------------------------
with tab_audit:
    st.caption("500 dernières opérations sur les fiches (le contenu médical n'est pas copié dans le journal).")
    labels_by_table = {"reg_" + c: register_label(c) for c in REGISTERS}
    actions = {
        "INSERT": "Création", "UPDATE": "Modification", "DELETE": "Suppression",
        "DELETE_APPROVED": "Suppression approuvée",
    }
    try:
        logs = repo.list_audit_logs(admin)
    except Exception as exc:
        show_error("Journal d'audit indisponible. Relancez initialisation.py pour le créer.", exc)
        logs = None
    if logs == []:
        st.info("Aucune opération enregistrée.")
    elif logs:
        table([
            {
                "Date": format_datetime(log["occurred_at"]),
                "Action": actions.get(log["action"], log["action"]),
                "Registre": labels_by_table.get(log["table_name"], log["table_name"]),
                "Poste": post_names.get(log.get("post_id"), ""),
                "Auteur": user_names.get(log.get("actor_id"), "Système / serveur"),
                "Référence fiche": str(log.get("record_id") or "")[:8],
            }
            for log in logs
        ])
