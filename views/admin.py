"""Espace ADMINISTRATEUR : programmes, postes, comptes, consultation et journal d'audit.

L'administrateur ne crée, ne modifie ni ne supprime de fiches de registre.
"""
import pandas as pd
import streamlit as st

from core import repository as repo
from core.auth import admin_client, require_role
from core.config import MIN_PASSWORD_LENGTH, NONE_LABEL, ROLES, ROLES_NEEDING_POST, ROLES_NEEDING_PROGRAM
from core.registres import read_only_registers
from core.ui import flash, format_datetime, page_header, show_error, table
from register_definitions import REGISTERS

_, me = require_role("admin")
admin = admin_client()

page_header("Administration", "Gestion des programmes, des postes de santé et des comptes utilisateurs.")


def register_label(code: str) -> str:
    return REGISTERS[code]["label"]


def delete_zone(key: str, label: str, blockers: list[str], on_delete) -> None:
    """Zone de suppression avec confirmation explicite ; bloquée si des dépendances existent."""
    with st.expander(f"Supprimer {label}", icon=":material/delete:"):
        if blockers:
            st.warning("Suppression impossible : " + " ; ".join(blockers) + ". Désactivez-le plutôt.")
            return
        st.warning("Cette suppression est définitive.")
        confirm = st.checkbox("Je confirme la suppression définitive", key=f"{key}_confirm")
        if st.button("Supprimer", type="primary", disabled=not confirm, key=f"{key}_delete"):
            try:
                on_delete()
            except Exception as exc:
                show_error("Suppression impossible.", exc)
            else:
                flash("Suppression effectuée.")
                st.rerun()


def records_count(column: str, value: str) -> int:
    """Nombre total de fiches (tous registres) liées à un poste ou à un auteur."""
    total = 0
    for code in REGISTERS:
        total += admin.table(repo.table_name(code)).select("id", count="exact").eq(column, value).limit(1).execute().count or 0
    return total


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
def validate_assignment(role: str, post_id, program_id, codes: list[str]) -> str | None:
    if role in ROLES_NEEDING_POST and not post_id:
        return "Ce rôle nécessite un poste de santé."
    if role in ROLES_NEEDING_PROGRAM and not program_id:
        return "Ce rôle nécessite un programme."
    if role == "agent_programme":
        if not codes:
            return "Attribuez au moins un registre à cet agent."
        allowed = set(repo.program_register_codes(admin, program_id))
        outside = [register_label(c) for c in codes if c not in allowed]
        if outside:
            return "Registres non rattachés au programme choisi : " + ", ".join(outside)
    return None


def normalized_assignment(role: str, post_id, program_id) -> dict:
    """N'enregistre que les affectations utiles au rôle."""
    return {
        "post_id": post_id if role in ROLES_NEEDING_POST else None,
        "program_id": program_id if role in ROLES_NEEDING_PROGRAM else None,
    }


post_options = [None] + [p["id"] for p in posts]
program_options = [None] + [p["id"] for p in programs]


def post_label(value) -> str:
    return NONE_LABEL if value is None else post_names.get(value, value)


def program_label(value) -> str:
    return NONE_LABEL if value is None else program_names.get(value, value)


with tab_users:
    with st.expander("Créer un compte", icon=":material/person_add:"):
        st.caption(
            "Le poste est requis pour les chefs de poste et les agents ; le programme pour les chefs de programme "
            "et les agents. Les registres d'un agent doivent appartenir à son programme."
        )
        with st.form("admin_create_user"):
            c1, c2 = st.columns(2)
            email = c1.text_input("Adresse e-mail *")
            display = c2.text_input("Nom complet *")
            password = c1.text_input(
                f"Mot de passe provisoire * ({MIN_PASSWORD_LENGTH} caractères minimum)", type="password",
                help="L'utilisateur devra le remplacer lors de sa première connexion.",
            )
            role = c2.selectbox("Rôle *", list(ROLES), format_func=ROLES.get)
            post_id = c1.selectbox("Poste de santé", post_options, format_func=post_label)
            program_id = c2.selectbox("Programme", program_options, format_func=program_label)
            codes = st.multiselect("Registres attribués (agents uniquement)", list(REGISTERS), format_func=register_label)
            submitted = st.form_submit_button("Créer le compte", type="primary")
        if submitted:
            error = None
            if not email.strip() or "@" not in email or not display.strip():
                error = "L'adresse e-mail et le nom complet sont obligatoires."
            elif len(password) < MIN_PASSWORD_LENGTH:
                error = f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
            else:
                error = validate_assignment(role, post_id, program_id, codes)
            if error:
                st.error(error)
            else:
                uid = None
                try:
                    created = admin.auth.admin.create_user({
                        "email": email.strip().lower(), "password": password, "email_confirm": True,
                        "user_metadata": {"display_name": display.strip()},
                    })
                    uid = created.user.id
                    admin.table("profiles").upsert({
                        "id": uid, "display_name": display.strip(), "role": role, "is_active": True,
                        "must_change_password": True,
                        **normalized_assignment(role, post_id, program_id),
                    }).execute()
                    repo.set_user_registers(admin, uid, codes if role == "agent_programme" else [])
                    flash("Compte créé.")
                    st.rerun()
                except Exception as exc:
                    if uid:  # Évite un compte d'authentification orphelin sans profil.
                        try:
                            admin.auth.admin.delete_user(uid)
                        except Exception:
                            pass
                    show_error("Création du compte impossible (adresse déjà utilisée ?).", exc)

    st.subheader("Comptes existants")
    table([
        {
            "Nom": u.get("display_name") or "",
            "Rôle": ROLES.get(u.get("role"), u.get("role")),
            "Poste": post_names.get(u.get("post_id"), ""),
            "Programme": program_names.get(u.get("program_id"), ""),
            "Statut": "Actif" if u["is_active"] else "Désactivé",
            "Créé le": format_datetime(u.get("created_at")),
        }
        for u in users
    ])

    if users:
        st.subheader("Modifier un compte")
        user_id = st.selectbox(
            "Compte", [u["id"] for u in users],
            format_func=lambda v: f"{user_names.get(v) or 'Sans nom'} — {ROLES.get(next(u['role'] for u in users if u['id'] == v), '')}",
            key="edit_user_choice",
        )
        target = next(u for u in users if u["id"] == user_id)
        current_codes = repo.user_register_codes(admin, user_id)
        with st.form(f"admin_edit_user_{user_id}"):
            c1, c2 = st.columns(2)
            new_name = c1.text_input("Nom complet *", value=target.get("display_name") or "")
            new_role = c2.selectbox(
                "Rôle *", list(ROLES), format_func=ROLES.get,
                index=list(ROLES).index(target["role"]) if target.get("role") in ROLES else 0,
            )
            new_post = c1.selectbox(
                "Poste affecté", post_options, format_func=post_label,
                index=post_options.index(target.get("post_id")) if target.get("post_id") in post_options else 0,
            )
            new_program = c2.selectbox(
                "Programme affecté", program_options, format_func=program_label,
                index=program_options.index(target.get("program_id")) if target.get("program_id") in program_options else 0,
            )
            new_codes = st.multiselect(
                "Registres attribués (agents uniquement)", list(REGISTERS),
                default=current_codes, format_func=register_label,
            )
            new_password = st.text_input(
                "Nouveau mot de passe provisoire (laisser vide pour ne pas changer)", type="password"
            )
            active = st.toggle("Compte actif", value=bool(target.get("is_active", True)))
            save = st.form_submit_button("Mettre à jour le compte", type="primary")
        if save:
            error = validate_assignment(new_role, new_post, new_program, new_codes)
            if not new_name.strip():
                error = "Le nom complet est obligatoire."
            elif user_id == me["id"] and (not active or new_role != "admin"):
                error = "Vous ne pouvez ni désactiver votre propre compte ni retirer votre rôle d'administrateur."
            elif new_password and len(new_password) < MIN_PASSWORD_LENGTH:
                error = f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
            if error:
                st.error(error)
            else:
                try:
                    admin.table("profiles").update({
                        "display_name": new_name.strip(), "role": new_role, "is_active": active,
                        **normalized_assignment(new_role, new_post, new_program),
                    }).eq("id", user_id).execute()
                    repo.set_user_registers(admin, user_id, new_codes if new_role == "agent_programme" else [])
                    if new_password:
                        admin.auth.admin.update_user_by_id(user_id, {"password": new_password})
                        # Mot de passe défini par l'admin = provisoire, sauf pour son propre compte.
                        if user_id != me["id"]:
                            admin.table("profiles").update({"must_change_password": True}).eq("id", user_id).execute()
                    flash("Compte mis à jour.")
                    st.rerun()
                except Exception as exc:
                    show_error("Modification du compte impossible.", exc)

        blockers = []
        if user_id == me["id"]:
            blockers.append("vous ne pouvez pas supprimer votre propre compte")
        else:
            try:
                n_records = records_count("created_by", user_id)
            except Exception:
                n_records = 0
            if n_records:
                blockers.append(f"{n_records} fiche(s) saisie(s) par ce compte")
        delete_zone(
            f"del_user_{user_id}", "ce compte", blockers,
            lambda: admin.auth.admin.delete_user(user_id),
        )

# --- Registres (lecture seule) ------------------------------------------------------------
with tab_registers:
    st.caption("Consultation en lecture seule : l'administrateur ne crée, ne modifie ni ne supprime de fiches.")
    read_only_registers(list(REGISTERS), key="admin_registers", post_filter=True)

# --- Journal d'audit ----------------------------------------------------------------------
with tab_audit:
    st.caption("500 dernières opérations sur les fiches (le contenu médical n'est pas copié dans le journal).")
    labels_by_table = {"reg_" + c: register_label(c) for c in REGISTERS}
    actions = {"INSERT": "Création", "UPDATE": "Modification", "DELETE": "Suppression"}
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
