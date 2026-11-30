"""Génération des formulaires de saisie à partir de register_definitions.REGISTERS."""
from datetime import date

import streamlit as st

PLACEHOLDER = "Sélectionner…"

def to_integer(value) -> int | None:
    """Tous les champs numériques des registres sont des nombres entiers (sans décimales)."""
    if value in (None, ""):
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _to_date(value) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def render_field(field: dict, prefix: str, existing: dict | None = None):
    """Affiche le widget adapté au type du champ et renvoie une valeur sérialisable en JSON."""
    key, label = field["key"], field["label"]
    value = (existing or {}).get(key)
    kind = field.get("type", "text")
    widget_key = f"{prefix}__f_{key}"

    if kind == "textarea":
        return st.text_area(label, value=str(value or ""), key=widget_key, height=80).strip()
    if kind == "number":
        return st.number_input(
            label, min_value=0, value=to_integer(value), step=1, format="%d", placeholder="—", key=widget_key,
        )
    if kind == "date":
        result = st.date_input(label, value=_to_date(value), format="DD/MM/YYYY", key=widget_key)
        return result.isoformat() if result else None
    if kind == "select" and field.get("options"):
        options = field["options"]
        return st.selectbox(
            label,
            options,
            index=options.index(value) if value in options else None,
            placeholder=PLACEHOLDER,
            key=widget_key,
        )
    if kind == "checkbox":
        return st.checkbox(label, value=bool(value), key=widget_key)
    return st.text_input(label, value=str(value or ""), key=widget_key).strip()


def render_fields(fields: list[dict], prefix: str, existing: dict | None = None, columns: int = 2) -> dict:
    """Disposition en grille : les zones de texte longues occupent toute la largeur."""
    payload: dict = {}
    short, long_ = [], []
    for field in fields:
        (long_ if field.get("type") == "textarea" else short).append(field)
    cols = st.columns(columns)
    for index, field in enumerate(short):
        with cols[index % columns]:
            payload[field["key"]] = render_field(field, prefix, existing)
    for field in long_:
        payload[field["key"]] = render_field(field, prefix, existing)
    # Conserver l'ordre de définition du registre.
    return {field["key"]: payload[field["key"]] for field in fields}


def is_empty_payload(payload: dict) -> bool:
    return all(value in (None, "", False) for value in payload.values())
