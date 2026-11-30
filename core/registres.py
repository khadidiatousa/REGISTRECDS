"""Vues métier réutilisables : consultation en lecture seule et espace de saisie des agents."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from supabase import Client

from core import repository as repo
from core.auth import admin_client
from core.forms import is_empty_payload, render_fields
from core.ui import csv_download, flash, format_date, format_datetime, show_error, table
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

    col1, col2, col3 = st.columns([2, 1.3, 1.5])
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
        st.info("Aucune fiche trouvée pour ces critères.")
        return
    frame = records_frame(rows, code, post_names, user_names)
    m1, m2, m3 = st.columns(3)
    m1.metric("Fiches", len(frame))
    m2.metric("Structures concernées", frame["Structure"].nunique())
    m3.metric("Agents de saisie", frame["Saisi par"].nunique())
    search = st.text_input("Rechercher dans les fiches", key=f"{key}_search", placeholder="Nom, adresse, diagnostic…")
    if search:
        mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)
        frame = frame[mask]
    table(frame)
    csv_download(frame, f"{code}_{date.today().isoformat()}.csv", key=f"{key}_csv")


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
    form_key = f"form_{code}_{existing['id'] if existing else 'new'}"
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
        # Réinitialise les champs du formulaire avant de recharger la page.
        for widget_key in [k for k in st.session_state if str(k).startswith(form_key)]:
            del st.session_state[widget_key]
        flash("Fiche mise à jour." if existing else "Fiche enregistrée.")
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

    code = st.selectbox("Registre", codes, format_func=lambda c: REGISTERS[c]["label"], key="agent_code")
    tab_new, tab_list, tab_requests = st.tabs([
        ":material/add_circle: Nouvelle fiche",
        ":material/list: Fiches de ma structure",
        ":material/pending_actions: Mes demandes de suppression",
    ])

    with tab_new:
        record_form(client, code, profile)

    # Rendu avant l'onglet des fiches, dont le code peut s'interrompre (aucune fiche…).
    with tab_requests:
        my_deletion_requests(profile)

    with tab_list:
        try:
            rows = repo.fetch_records(client, code, post_id=profile["post_id"], limit=500)
        except Exception as exc:
            show_error("Historique indisponible.", exc)
            return
        if not rows:
            st.info("Aucune fiche enregistrée pour ce registre.")
            return
        frame = records_frame(rows, code).drop(columns=["Structure", "Saisi par"])
        st.caption(f"{len(rows)} fiche(s) — 500 plus récentes affichées.")
        table(frame)

        st.subheader("Modifier une fiche ou demander sa suppression")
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
        with st.expander("Demander la suppression de cette fiche", icon=":material/delete:"):
            deletion_request_form(code, profile, selected, describe(selected_id))


REQUEST_STATUS = {"pending": "En attente", "approved": "Approuvée", "rejected": "Rejetée"}


def deletion_request_form(code: str, profile: dict, record: dict, summary: str) -> None:
    """La suppression d'une fiche est soumise à l'approbation du chef de programme."""
    admin = admin_client()
    try:
        pending = [
            r for r in repo.list_deletion_requests(admin, program_id=profile["program_id"], status="pending")
            if r["record_id"] == record["id"] and r["register_code"] == code
        ]
    except Exception as exc:
        show_error("Demandes de suppression indisponibles.", exc)
        return
    if pending:
        st.info("Une demande de suppression est déjà en attente d'approbation pour cette fiche.")
        return
    st.caption("La fiche ne sera supprimée qu'après approbation par le chef de programme.")
    with st.form(f"delete_request_{record['id']}", clear_on_submit=True):
        reason = st.text_area("Motif de la suppression *", height=80, placeholder="Doublon, erreur de saisie…")
        submitted = st.form_submit_button("Envoyer la demande", type="primary", icon=":material/send:")
    if submitted:
        if not reason.strip():
            st.error("Le motif est obligatoire.")
            return
        try:
            repo.create_deletion_request(admin, {
                "register_code": code,
                "record_id": record["id"],
                "post_id": profile["post_id"],
                "program_id": profile["program_id"],
                "requested_by": profile["id"],
                "reason": reason.strip(),
                "record_summary": summary,
            })
        except Exception as exc:
            show_error("Envoi de la demande impossible.", exc)
        else:
            flash("Demande de suppression envoyée au chef de programme.")
            st.rerun()


def my_deletion_requests(profile: dict) -> None:
    try:
        requests = repo.list_deletion_requests(admin_client(), requested_by=profile["id"])
    except Exception as exc:
        show_error("Demandes de suppression indisponibles.", exc)
        return
    if not requests:
        st.info("Vous n'avez envoyé aucune demande de suppression.")
        return
    table([
        {
            "Envoyée le": format_datetime(r["created_at"]),
            "Registre": REGISTERS.get(r["register_code"], {}).get("label", r["register_code"]),
            "Fiche": r.get("record_summary") or str(r["record_id"])[:8],
            "Motif": r["reason"],
            "Statut": REQUEST_STATUS.get(r["status"], r["status"]),
            "Commentaire du chef": r.get("review_comment") or "",
            "Traitée le": format_datetime(r.get("reviewed_at")),
        }
        for r in requests
    ])
