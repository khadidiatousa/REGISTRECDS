"""Espace ADMINISTRATEUR, découpé en pages : tableau de bord, programmes, structures,
utilisateurs, registres (lecture seule) et journal d'audit.

L'administrateur ne crée, ne modifie ni ne supprime de fiches de registre.
"""
import pandas as pd
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.comptes import delete_zone, records_count, register_label, user_management
from core.config import FACILITY_TYPES, ROLES
from core.registres import read_only_registers
from core.ui import flash, format_datetime, kpi_cards, page_header, section_title, show_error, table
from register_definitions import REGISTERS


def _context():
    """Contrôle du rôle et chargement des référentiels communs à toutes les pages admin."""
    _, me = require_role("admin")
    admin = admin_client()
    try:
        posts = repo.list_posts(admin)
        programs = repo.list_programs(admin)
        users = repo.list_profiles(admin)
    except Exception as exc:
        show_error("Chargement des référentiels impossible. Avez-vous exécuté initialisation.py ?", exc)
        st.stop()
    return me, admin, posts, programs, users


def _short(label: str) -> str:
    """« Registre de consultation prénatale » -> « Consultation prénatale »."""
    for prefix in ("Registre des ", "Registre de ", "Registre d’", "Registre d'"):
        if label.startswith(prefix):
            label = label[len(prefix):]
            break
    return label[:1].upper() + label[1:]


# --- Tableau de bord ----------------------------------------------------------------------
def dashboard() -> None:
    _, admin, posts, programs, users = _context()
    page_header("Tableau de bord", "Vue d'ensemble de l'activité des registres", "📊")
    try:
        counts = {code: repo.count_records(admin, code) for code in REGISTERS}
    except Exception as exc:
        show_error("Statistiques des registres indisponibles.", exc)
        counts = {}
    kpi_cards([
        ("🗂️", sum(1 for p in programs if p["is_active"]), "Programmes actifs", "teal"),
        ("🏥", sum(1 for p in posts if p["is_active"]), "Structures actives", "blue"),
        ("👥", sum(1 for u in users if u["is_active"]), "Comptes actifs", "violet"),
        ("📄", sum(counts.values()), "Fiches enregistrées", "amber"),
    ])
    left, right = st.columns([3, 2], gap="medium")
    with left, st.container(border=True):
        section_title("Fiches par registre")
        if counts and sum(counts.values()):
            frame = pd.DataFrame(
                [{"Registre": _short(register_label(c)), "Fiches": n} for c, n in counts.items()]
            ).sort_values("Fiches", ascending=False)
            st.bar_chart(frame, x="Registre", y="Fiches", horizontal=True, height=360, color="#0d9488")
        else:
            st.info("Aucune fiche enregistrée pour le moment.", icon=":material/info:")
    with right:
        with st.container(border=True):
            section_title("Comptes par rôle")
            table([
                {"Rôle": label, "Comptes": sum(1 for u in users if u.get("role") == code)}
                for code, label in ROLES.items()
            ])
        with st.container(border=True):
            section_title("Structures par type")
            table([
                {"Type": label, "Structures": sum(1 for p in posts if (p.get("type") or "poste") == code)}
                for code, label in FACILITY_TYPES.items()
            ])


# --- Programmes ---------------------------------------------------------------------------
def programs_page() -> None:
    _, admin, _, programs, users = _context()
    page_header("Programmes", "Programmes de santé et registres qui leur sont rattachés", "🗂️")
    program_names = {p["id"]: p["name"] for p in programs}

    with st.expander("Nouveau programme", icon=":material/add_circle:", expanded=not programs):
        with st.form("admin_create_program", clear_on_submit=True, border=False):
            name = st.text_input("Nom du programme *", placeholder="Ex. Santé de la mère et de l'enfant")
            codes = st.multiselect("Registres rattachés *", list(REGISTERS), format_func=register_label)
            submitted = st.form_submit_button("Créer le programme", type="primary", icon=":material/add:")
        if submitted:
            if not name.strip() or not codes:
                st.error("Indiquez un nom et au moins un registre.")
            else:
                try:
                    created = admin.table("programs").insert({"name": name.strip(), "is_active": True}).execute().data[0]
                    repo.set_program_registers(admin, created["id"], codes)
                    repo.sync_program_chefs(admin, created["id"])
                    flash("Programme créé.")
                    st.rerun()
                except Exception as exc:
                    show_error("Création du programme impossible (nom déjà utilisé ?).", exc)

    if not programs:
        st.info("Aucun programme pour le moment. Créez le premier ci-dessus.", icon=":material/info:")
        return

    with st.container(border=True):
        section_title("Liste des programmes", f"{len(programs)} programme(s)")
        table([
            {
                "Programme": p["name"],
                "Statut": "🟢 Actif" if p["is_active"] else "⚪ Inactif",
                "Registres": ", ".join(register_label(c) for c in repo.program_register_codes(admin, p["id"])),
                "Créé le": format_datetime(p["created_at"]),
            }
            for p in programs
        ])

    with st.container(border=True):
        section_title("Modifier un programme")
        program_id = st.selectbox("Programme", list(program_names), format_func=program_names.get, key="program_choice")
        chosen = next(p for p in programs if p["id"] == program_id)
        with st.form(f"admin_edit_program_{program_id}", border=False):
            new_name = st.text_input("Nom *", value=chosen["name"])
            new_codes = st.multiselect(
                "Registres du programme *", list(REGISTERS),
                default=repo.program_register_codes(admin, program_id), format_func=register_label,
            )
            active = st.toggle("Programme actif", value=bool(chosen["is_active"]))
            save = st.form_submit_button("Enregistrer", type="primary", icon=":material/save:")
        if save:
            if not new_name.strip() or not new_codes:
                st.error("Le nom et au moins un registre sont obligatoires.")
            else:
                try:
                    admin.table("programs").update({"name": new_name.strip(), "is_active": active}).eq("id", program_id).execute()
                    repo.set_program_registers(admin, program_id, new_codes)
                    repo.sync_program_chefs(admin, program_id)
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


# --- Structures de santé (postes et centres) ------------------------------------------------
def structures_page() -> None:
    _, admin, posts, _, users = _context()
    page_header("Structures de santé", "Postes et centres de santé", "🏥")
    post_names = repo.facility_names(posts)

    with st.expander("Nouvelle structure", icon=":material/add_circle:", expanded=not posts):
        with st.form("admin_create_post", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            post_name = c1.text_input("Nom de la structure *")
            post_type = c2.selectbox("Type *", list(FACILITY_TYPES), format_func=FACILITY_TYPES.get)
            district = c1.text_input("District sanitaire")
            address = c2.text_input("Adresse")
            submitted = st.form_submit_button("Créer la structure", type="primary", icon=":material/add:")
        if submitted:
            if not post_name.strip():
                st.error("Le nom de la structure est obligatoire.")
            else:
                try:
                    admin.table("posts").insert({
                        "name": post_name.strip(), "type": post_type, "district": district.strip(),
                        "address": address.strip(), "is_active": True,
                    }).execute()
                    flash(f"{FACILITY_TYPES[post_type]} créé.")
                    st.rerun()
                except Exception as exc:
                    show_error("Création de la structure impossible (nom déjà utilisé ?).", exc)

    if not posts:
        st.info("Aucune structure de santé pour le moment. Créez la première ci-dessus.", icon=":material/info:")
        return

    with st.container(border=True):
        head, filt = st.columns([2, 1.4])
        with head:
            section_title("Liste des structures", f"{len(posts)} structure(s)")
        with filt:
            type_filter = st.segmented_control(
                "Type", list(FACILITY_TYPES), format_func=FACILITY_TYPES.get,
                key="post_type_filter", label_visibility="collapsed",
            )
        shown = [p for p in posts if not type_filter or (p.get("type") or "poste") == type_filter]
        table([
            {
                "Structure": p["name"], "Type": FACILITY_TYPES.get(p.get("type") or "poste", ""),
                "District": p.get("district") or "", "Adresse": p.get("address") or "",
                "Statut": "🟢 Active" if p["is_active"] else "⚪ Inactive", "Créée le": format_datetime(p["created_at"]),
            }
            for p in shown
        ])

    with st.container(border=True):
        section_title("Modifier une structure")
        post_choices = [p["id"] for p in shown] or [p["id"] for p in posts]
        post_id = st.selectbox("Structure", post_choices, format_func=post_names.get, key="post_choice")
        chosen = next(p for p in posts if p["id"] == post_id)
        with st.form(f"admin_edit_post_{post_id}", border=False):
            c1, c2 = st.columns(2)
            new_name = c1.text_input("Nom de la structure *", value=chosen.get("name") or "")
            types = list(FACILITY_TYPES)
            new_type = c2.selectbox(
                "Type *", types, format_func=FACILITY_TYPES.get,
                index=types.index(chosen.get("type")) if chosen.get("type") in types else 0,
            )
            new_district = c1.text_input("District", value=chosen.get("district") or "")
            new_address = c2.text_input("Adresse", value=chosen.get("address") or "")
            active = st.toggle("Structure active", value=bool(chosen.get("is_active", True)))
            save = st.form_submit_button("Enregistrer", type="primary", icon=":material/save:")
        if save:
            if not new_name.strip():
                st.error("Le nom de la structure est obligatoire.")
            else:
                try:
                    admin.table("posts").update({
                        "name": new_name.strip(), "type": new_type, "district": new_district.strip(),
                        "address": new_address.strip(), "is_active": active,
                    }).eq("id", post_id).execute()
                    flash("Structure mise à jour.")
                    st.rerun()
                except Exception as exc:
                    show_error("Modification de la structure impossible.", exc)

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
            f"del_post_{post_id}", "cette structure", blockers,
            lambda: admin.table("posts").delete().eq("id", post_id).execute(),
        )


# --- Utilisateurs -------------------------------------------------------------------------
def users_page() -> None:
    me, *_ = _context()
    page_header("Utilisateurs", "Comptes, rôles, affectations et registres attribués", "👥")
    user_management(me)


# --- Registres (lecture seule) ------------------------------------------------------------
def registers_page() -> None:
    _context()
    page_header("Registres", "Consultation en lecture seule de toutes les fiches", "📄")
    read_only_registers(list(REGISTERS), key="admin_registers", post_filter=True)


# --- Journal d'audit ----------------------------------------------------------------------
def audit_page() -> None:
    _, admin, posts, _, users = _context()
    page_header("Journal d'audit", "500 dernières opérations sur les fiches (sans contenu médical)", "🕘")
    post_names = repo.facility_names(posts)
    user_names = {u["id"]: u.get("display_name") or "" for u in users}
    labels_by_table = {"reg_" + c: register_label(c) for c in REGISTERS}
    actions = {"INSERT": "➕ Création", "UPDATE": "✏️ Modification", "DELETE": "🗑️ Suppression"}
    try:
        logs = repo.list_audit_logs(admin)
    except Exception as exc:
        show_error("Journal d'audit indisponible. Relancez initialisation.py pour le créer.", exc)
        return
    if not logs:
        st.info("Aucune opération enregistrée.", icon=":material/info:")
        return
    with st.container(border=True):
        table([
            {
                "Date": format_datetime(log["occurred_at"]),
                "Action": actions.get(log["action"], log["action"]),
                "Registre": labels_by_table.get(log["table_name"], log["table_name"]),
                "Structure": post_names.get(log.get("post_id"), ""),
                "Auteur": user_names.get(log.get("actor_id"), "Système / serveur"),
                "Référence fiche": str(log.get("record_id") or "")[:8],
            }
            for log in logs
        ])


PAGES = {
    "Pilotage": [
        (dashboard, "Tableau de bord", ":material/dashboard:"),
        (audit_page, "Journal d'audit", ":material/history:"),
    ],
    "Gestion": [
        (programs_page, "Programmes", ":material/category:"),
        (structures_page, "Structures de santé", ":material/local_hospital:"),
        (users_page, "Utilisateurs", ":material/group:"),
    ],
    "Données": [
        (registers_page, "Registres", ":material/table_view:"),
    ],
}
