"""Vues métier réutilisables : consultation en lecture seule et espace de saisie des agents."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from supabase import Client

from core import repository as repo
from core.auth import admin_client
from core.forms import is_empty_payload, render_fields, to_integer
from core.ui import csv_download, flash, format_date, format_datetime, kpi_cards, section_title, show_error, table
from register_definitions import REGISTERS


def records_frame(rows: list[dict], code: str, post_names=None, user_names=None) -> pd.DataFrame:
    fields = REGISTERS[code]["fields"]
    out = []
    for row in rows:
        data = row.get("data") or {}
        item = {
            "Date": format_date(row.get("record_date")),
            "Structure": (post_names or {}).get(row.get("post_id"), ""),
            "Saisi par": (user_names or {}).get(row.get("created_by"), ""),
            "Saisi le": format_datetime(row.get("created_at")),
        }
        for field in fields:
            value = data.get(field["key"])
            if field.get("type") == "checkbox":
                value = "Oui" if value else "Non"
            elif field.get("type") == "date":
                value = format_date(value)
            elif field.get("type") == "number":
                value = to_integer(value)
            item[field["label"]] = "" if value is None else value
        item["Référence"] = str(row.get("id", ""))[:8]
        out.append(item)
    return pd.DataFrame(out)


def _period_filter(key: str) -> tuple[date | None, date | None]:
    today = date.today()
    period = st.date_input(
        "Période",
        value=(today - timedelta(days=90), today),
        format="DD/MM/YYYY",
        key=key,
    )
    if isinstance(period, (tuple, list)):
        start = period[0] if len(period) > 0 else None
        end = period[1] if len(period) > 1 else None
        return start, end
    return period, period


def read_only_registers(
    codes: list[str],
    key: str,
    post_id: str | None = None,
    post_filter: bool = False,
) -> None:
    """Consultation en lecture seule (client serveur) : utilisée par l'admin et les chefs."""
    codes = [c for c in codes if c in REGISTERS]
    if not codes:
        st.info("Aucun registre n'est associé à votre périmètre.")
        return
    admin = admin_client()
    try:
        posts = repo.list_posts(admin)
        users = repo.list_profiles(admin)
    except Exception as exc:
        show_error("Chargement des référentiels impossible.", exc)
        return
    post_names = repo.facility_names(posts)
    user_names = {u["id"]: u.get("display_name") or "" for u in users}

    filters = st.container(border=True)
    col1, col2, col3 = filters.columns([2, 1.3, 1.5])
    with col1:
        code = st.selectbox(
            "Registre", codes, format_func=lambda c: REGISTERS[c]["label"], key=f"{key}_code"
        )
    with col2:
        start, end = _period_filter(f"{key}_period")
    with col3:
        selected_post = post_id
        if post_filter:
            choices = [None] + [p["id"] for p in posts]
            selected_post = st.selectbox(
                "Structure de santé",
                choices,
                format_func=lambda v: "Toutes les structures" if v is None else post_names.get(v, v),
                key=f"{key}_post",
            )
    try:
        rows = repo.fetch_records(admin, code, post_id=selected_post, start=start, end=end)
    except Exception as exc:
        show_error("Lecture des fiches impossible.", exc)
        return
    if not rows:
        st.info("Aucune fiche trouvée pour ces critères.", icon=":material/search_off:")
        return
    frame = records_frame(rows, code, post_names, user_names)
    kpi_cards([
        ("📄", len(frame), "Fiches", "teal"),
        ("🏥", frame["Structure"].nunique(), "Structures concernées", "blue"),
        ("👤", frame["Saisi par"].nunique(), "Agents de saisie", "violet"),
    ])
    with st.container(border=True):
        c_search, c_export = st.columns([4, 1], vertical_alignment="bottom")
        search = c_search.text_input(
            "Rechercher", key=f"{key}_search", placeholder="🔎 Nom, adresse, diagnostic…", label_visibility="collapsed"
        )
        if search:
            mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)
            frame = frame[mask]
        with c_export:
            csv_download(frame, f"{code}_{date.today().isoformat()}.csv", key=f"{key}_csv")
        table(frame)


def _agent_codes(client: Client, profile: dict) -> list[str]:
    """Registres attribués à l'agent ET rattachés à son programme."""
    assigned = repo.user_register_codes(client, profile["id"])
    program_codes = set(repo.program_register_codes(admin_client(), profile["program_id"]))
    return [c for c in assigned if c in program_codes]


def _save_record(client: Client, code: str, profile: dict, record_date, payload, existing: dict | None) -> bool:
    if not record_date:
        st.error("La date de l'activité est obligatoire.")
        return False
    if is_empty_payload(payload):
        st.error("La fiche est vide : renseignez au moins un champ.")
        return False
    try:
        if existing:
            repo.update_record(
                client, code, existing["id"], profile["post_id"],
                {"record_date": record_date.isoformat(), "data": payload},
            )
        else:
            repo.insert_record(client, code, {
                "post_id": profile["post_id"],
                "created_by": profile["id"],
                "record_date": record_date.isoformat(),
                "data": payload,
            })
    except Exception as exc:
        show_error("Enregistrement impossible.", exc)
        return False
    return True


def record_form(client: Client, code: str, profile: dict, existing: dict | None = None) -> None:
    spec = REGISTERS[code]
    # Pour une nouvelle fiche, la clé du formulaire change après chaque enregistrement :
    # Streamlit recrée alors tous les champs, vides, prêts pour la saisie suivante.
    nonce_key = f"_new_form_nonce_{code}"
    nonce = st.session_state.get(nonce_key, 0)
    form_key = f"form_{code}_{existing['id']}" if existing else f"form_{code}_new_{nonce}"
    default_date = date.fromisoformat(existing["record_date"]) if existing else date.today()
    with st.form(form_key):
        record_date = st.date_input(
            "Date de l'activité *", value=default_date, format="DD/MM/YYYY", key=f"{form_key}__record_date"
        )
        payload = render_fields(spec["fields"], form_key, (existing or {}).get("data"))
        submitted = st.form_submit_button(
            "Mettre à jour la fiche" if existing else "Enregistrer la fiche",
            type="primary",
            icon=":material/save:",
        )
    if submitted and _save_record(client, code, profile, record_date, payload, existing):
        # Oublie les valeurs saisies et, pour une nouvelle fiche, passe à un formulaire vierge.
        for widget_key in [k for k in st.session_state if str(k).startswith(form_key)]:
            del st.session_state[widget_key]
        if not existing:
            st.session_state[nonce_key] = nonce + 1
        flash("Fiche mise à jour." if existing else "Fiche enregistrée. Le formulaire est prêt pour une nouvelle saisie.")
        st.rerun()


def agent_workspace(client: Client, profile: dict) -> None:
    try:
        codes = _agent_codes(client, profile)
    except Exception as exc:
        show_error("Impossible de charger vos autorisations.", exc)
        return
    if not codes:
        st.warning("Aucun registre ne vous a été attribué pour votre programme. Contactez l'administrateur.")
        return

    with st.container(border=True):
        code = st.selectbox(
            "Registre de travail", codes, format_func=lambda c: REGISTERS[c]["label"], key="agent_code"
        )
    tab_new, tab_list = st.tabs([":material/add_circle: Nouvelle fiche", ":material/list: Mes fiches"])

    with tab_new:
        st.caption("Les champs marqués * sont obligatoires. Les autres peuvent rester vides.")
        record_form(client, code, profile)

    with tab_list:
        try:
            rows = repo.fetch_records(client, code, post_id=profile["post_id"], created_by=profile["id"], limit=500)
        except Exception as exc:
            show_error("Historique indisponible.", exc)
            return
        if not rows:
            st.info("Vous n'avez encore enregistré aucune fiche dans ce registre.", icon=":material/info:")
            return
        frame = records_frame(rows, code).drop(columns=["Structure", "Saisi par"])
        with st.container(border=True):
            section_title("Mes fiches", f"{len(rows)} fiche(s) saisie(s) par vous — les 500 plus récentes sont affichées")
            table(frame)

        section_title("Modifier ou supprimer une fiche")
        by_id = {row["id"]: row for row in rows}
        first_field = REGISTERS[code]["fields"][0]["key"] if REGISTERS[code]["fields"] else None

        def describe(record_id: str) -> str:
            row = by_id[record_id]
            hint = (row.get("data") or {}).get(first_field) if first_field else None
            hint = f" — {hint}" if hint not in (None, "") else ""
            return f"{format_date(row['record_date'])}{hint} (réf. {record_id[:8]})"

        selected_id = st.selectbox("Fiche", list(by_id), format_func=describe, key=f"agent_select_{code}")
        selected = by_id[selected_id]
        with st.expander("Modifier cette fiche", icon=":material/edit:"):
            record_form(client, code, profile, selected)
        with st.expander("Supprimer cette fiche", icon=":material/delete:"):
            st.warning("La suppression est définitive. Elle reste tracée dans le journal d'audit.")
            confirm = st.checkbox("Je confirme la suppression définitive", key=f"agent_confirm_{selected_id}")
            if st.button("Supprimer", type="primary", disabled=not confirm, key=f"agent_delete_{selected_id}"):
                try:
                    repo.delete_record(client, code, selected_id, profile["post_id"])
                except Exception as exc:
                    show_error("Suppression impossible.", exc)
                else:
                    flash("Fiche supprimée.")
                    st.rerun()

