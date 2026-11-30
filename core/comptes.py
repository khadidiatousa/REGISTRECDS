"""Gestion des comptes utilisateurs, partagée par l'administrateur et les chefs de programme.

- Administrateur : tous les rôles, tous les postes et programmes.
- Chef de programme : uniquement les agents de son programme, affectés à un poste existant
  (les postes sont créés par l'administrateur).
"""
import streamlit as st

from core import repository as repo
from core.auth import admin_client
from core.config import MIN_PASSWORD_LENGTH, NONE_LABEL, ROLES, ROLES_NEEDING_POST, ROLES_NEEDING_PROGRAM
from core.ui import flash, format_datetime, show_error, table
from register_definitions import REGISTERS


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
    admin = admin_client()
    total = 0
    for code in REGISTERS:
        total += (
            admin.table(repo.table_name(code)).select("id", count="exact").eq(column, value).limit(1).execute().count
            or 0
        )
    return total


def _validate(role: str, post_id, program_id, codes: list[str]) -> str | None:
    if role in ROLES_NEEDING_POST and not post_id:
        return "Ce rôle nécessite un poste de santé."
    if role in ROLES_NEEDING_PROGRAM and not program_id:
        return "Ce rôle nécessite un programme."
    if role == "agent_programme":
        if not codes:
            return "Attribuez au moins un registre à cet agent."
        allowed = set(repo.program_register_codes(admin_client(), program_id))
        outside = [register_label(c) for c in codes if c not in allowed]
        if outside:
            return "Registres non rattachés au programme choisi : " + ", ".join(outside)
    return None


def _assignment(role: str, post_id, program_id) -> dict:
    """N'enregistre que les affectations utiles au rôle."""
    return {
        "post_id": post_id if role in ROLES_NEEDING_POST else None,
        "program_id": program_id if role in ROLES_NEEDING_PROGRAM else None,
    }


def _password_error(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
    return None


def user_management(me: dict, program_scope: str | None = None) -> None:
    """Création, modification et suppression de comptes.

    program_scope : identifiant du programme du chef de programme (None pour l'administrateur).
    """
    admin = admin_client()
    scoped = program_scope is not None
    try:
        posts = repo.list_posts(admin, active_only=scoped)
        programs = repo.list_programs(admin)
        users = repo.list_profiles(admin)
    except Exception as exc:
        show_error("Chargement des comptes impossible.", exc)
        return

    post_names = {p["id"]: p["name"] for p in posts}
    program_names = {p["id"]: p["name"] for p in programs}
    if scoped:
        roles = ["agent_programme"]
        users = [u for u in users if u.get("role") == "agent_programme" and u.get("program_id") == program_scope]
        register_choices = repo.program_register_codes(admin, program_scope)
    else:
        roles = list(ROLES)
        register_choices = list(REGISTERS)

    post_options = [None] + [p["id"] for p in posts]
    program_options = [None] + [p["id"] for p in programs]

    def post_label(value) -> str:
        return NONE_LABEL if value is None else post_names.get(value, value)

    def program_label(value) -> str:
        return NONE_LABEL if value is None else program_names.get(value, value)

    # --- Création ---------------------------------------------------------------------
    with st.expander("Créer un compte", icon=":material/person_add:"):
        if scoped:
            st.caption(
                f"Le compte sera un agent du programme « {program_names.get(program_scope, '')} ». "
                "Les postes de santé sont créés par l'administrateur."
            )
        else:
            st.caption(
                "Le poste est requis pour les chefs de poste et les agents ; le programme pour les chefs de "
                "programme et les agents. Les registres d'un agent doivent appartenir à son programme."
            )
        with st.form(f"create_user_{program_scope or 'all'}"):
            c1, c2 = st.columns(2)
            email = c1.text_input("Adresse e-mail *")
            display = c2.text_input("Nom complet *")
            password = c1.text_input(
                f"Mot de passe provisoire * ({MIN_PASSWORD_LENGTH} caractères minimum)", type="password",
                help="L'utilisateur devra le remplacer lors de sa première connexion.",
            )
            role = c2.selectbox("Rôle *", roles, format_func=ROLES.get, disabled=scoped)
            post_id = c1.selectbox("Poste de santé", post_options, format_func=post_label)
            if scoped:
                program_id = program_scope
                c2.text_input("Programme", value=program_label(program_scope), disabled=True)
            else:
                program_id = c2.selectbox("Programme", program_options, format_func=program_label)
            codes = st.multiselect(
                "Registres attribués (agents uniquement)", register_choices, format_func=register_label
            )
            submitted = st.form_submit_button("Créer le compte", type="primary")
        if submitted:
            if not email.strip() or "@" not in email or not display.strip():
                error = "L'adresse e-mail et le nom complet sont obligatoires."
            else:
                error = _password_error(password) or _validate(role, post_id, program_id, codes)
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
                        "must_change_password": True, **_assignment(role, post_id, program_id),
                    }).execute()
                    repo.set_user_registers(admin, uid, codes if role == "agent_programme" else [])
                except Exception as exc:
                    if uid:  # Évite un compte d'authentification orphelin sans profil.
                        try:
                            admin.auth.admin.delete_user(uid)
                        except Exception:
                            pass
                    show_error("Création du compte impossible (adresse déjà utilisée ?).", exc)
                else:
                    flash("Compte créé.")
                    st.rerun()

    # --- Liste ------------------------------------------------------------------------
    st.subheader("Comptes existants")
    if not users:
        st.info("Aucun compte dans ce périmètre.")
        return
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

    # --- Modification -----------------------------------------------------------------
    st.subheader("Modifier un compte")
    by_id = {u["id"]: u for u in users}
    user_id = st.selectbox(
        "Compte", list(by_id),
        format_func=lambda v: f"{by_id[v].get('display_name') or 'Sans nom'} — {ROLES.get(by_id[v].get('role'), '')}",
        key=f"edit_user_choice_{program_scope or 'all'}",
    )
    target = by_id[user_id]
    current_codes = repo.user_register_codes(admin, user_id)
    is_me = user_id == me["id"]
    with st.form(f"edit_user_{user_id}"):
        c1, c2 = st.columns(2)
        new_name = c1.text_input("Nom complet *", value=target.get("display_name") or "")
        new_role = c2.selectbox(
            "Rôle *", roles, format_func=ROLES.get, disabled=scoped,
            index=roles.index(target["role"]) if target.get("role") in roles else 0,
        )
        new_post = c1.selectbox(
            "Poste affecté", post_options, format_func=post_label,
            index=post_options.index(target.get("post_id")) if target.get("post_id") in post_options else 0,
        )
        if scoped:
            new_program = program_scope
            c2.text_input("Programme affecté", value=program_label(program_scope), disabled=True)
        else:
            new_program = c2.selectbox(
                "Programme affecté", program_options, format_func=program_label,
                index=program_options.index(target.get("program_id")) if target.get("program_id") in program_options else 0,
            )
        new_codes = st.multiselect(
            "Registres attribués (agents uniquement)", register_choices,
            default=[c for c in current_codes if c in register_choices], format_func=register_label,
        )
        new_password = st.text_input("Nouveau mot de passe provisoire (laisser vide pour ne pas changer)", type="password")
        active = st.toggle("Compte actif", value=bool(target.get("is_active", True)))
        save = st.form_submit_button("Mettre à jour le compte", type="primary")
    if save:
        if not new_name.strip():
            error = "Le nom complet est obligatoire."
        elif is_me and (not active or new_role != me.get("role")):
            error = "Vous ne pouvez ni désactiver votre propre compte ni changer votre rôle."
        elif new_password and _password_error(new_password):
            error = _password_error(new_password)
        else:
            error = _validate(new_role, new_post, new_program, new_codes)
        if error:
            st.error(error)
        else:
            try:
                admin.table("profiles").update({
                    "display_name": new_name.strip(), "role": new_role, "is_active": active,
                    **_assignment(new_role, new_post, new_program),
                }).eq("id", user_id).execute()
                repo.set_user_registers(admin, user_id, new_codes if new_role == "agent_programme" else [])
                if new_password:
                    admin.auth.admin.update_user_by_id(user_id, {"password": new_password})
                    # Un mot de passe défini par un tiers est provisoire.
                    if not is_me:
                        admin.table("profiles").update({"must_change_password": True}).eq("id", user_id).execute()
            except Exception as exc:
                show_error("Modification du compte impossible.", exc)
            else:
                flash("Compte mis à jour.")
                st.rerun()

    # --- Suppression ------------------------------------------------------------------
    blockers = []
    if is_me:
        blockers.append("vous ne pouvez pas supprimer votre propre compte")
    else:
        try:
            n_records = records_count("created_by", user_id)
        except Exception:
            n_records = 0
        if n_records:
            blockers.append(f"{n_records} fiche(s) saisie(s) par ce compte")
    delete_zone(f"del_user_{user_id}", "ce compte", blockers, lambda: admin.auth.admin.delete_user(user_id))
