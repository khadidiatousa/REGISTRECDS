"""Accès aux données (requêtes Supabase) partagé par les différents espaces."""
from datetime import date, datetime, timezone

from supabase import Client

from core.config import FACILITY_TYPES, MAX_RECORDS_DISPLAYED
from register_definitions import REGISTERS


def table_name(code: str) -> str:
    if code not in REGISTERS:
        raise ValueError(f"Code de registre inconnu : {code}")
    return "reg_" + code


# --- Référentiels -------------------------------------------------------------------------

def list_posts(client: Client, active_only: bool = False) -> list[dict]:
    query = client.table("posts").select("id,name,type,district,address,is_active,created_at").order("name")
    if active_only:
        query = query.eq("is_active", True)
    return query.execute().data or []


def facility_label(post: dict) -> str:
    """Nom affiché d'une structure : « Nom (Centre de santé) »."""
    kind = FACILITY_TYPES.get(post.get("type") or "poste", "Structure")
    return f"{post['name']} ({kind})"


def facility_names(posts: list[dict]) -> dict:
    return {p["id"]: facility_label(p) for p in posts}


def list_programs(client: Client, active_only: bool = False) -> list[dict]:
    query = client.table("programs").select("id,name,is_active,created_at").order("name")
    if active_only:
        query = query.eq("is_active", True)
    return query.execute().data or []


def list_profiles(client: Client) -> list[dict]:
    return (
        client.table("profiles")
        .select("id,display_name,role,post_id,program_id,is_active,created_at")
        .order("display_name")
        .execute()
        .data
        or []
    )


def program_register_codes(client: Client, program_id: str) -> list[str]:
    rows = (
        client.table("program_register_access")
        .select("register_code")
        .eq("program_id", program_id)
        .execute()
        .data
        or []
    )
    return [r["register_code"] for r in rows if r["register_code"] in REGISTERS]


def user_register_codes(client: Client, user_id: str) -> list[str]:
    rows = (
        client.table("user_register_access")
        .select("register_code")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    return [r["register_code"] for r in rows if r["register_code"] in REGISTERS]


def set_program_registers(client: Client, program_id: str, codes: list[str]) -> None:
    current = set(program_register_codes(client, program_id))
    wanted = set(codes)
    removed = current - wanted
    if removed:
        client.table("program_register_access").delete().eq("program_id", program_id).in_(
            "register_code", sorted(removed)
        ).execute()
    added = wanted - current
    if added:
        client.table("program_register_access").insert(
            [{"program_id": program_id, "register_code": c} for c in sorted(added)]
        ).execute()


def set_user_registers(client: Client, user_id: str, codes: list[str]) -> None:
    current = set(user_register_codes(client, user_id))
    wanted = set(codes)
    removed = current - wanted
    if removed:
        client.table("user_register_access").delete().eq("user_id", user_id).in_(
            "register_code", sorted(removed)
        ).execute()
    added = wanted - current
    if added:
        client.table("user_register_access").insert(
            [{"user_id": user_id, "register_code": c} for c in sorted(added)]
        ).execute()


# --- Fiches de registres ------------------------------------------------------------------

def fetch_records(
    client: Client,
    code: str,
    post_id: str | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: int = MAX_RECORDS_DISPLAYED,
) -> list[dict]:
    query = client.table(table_name(code)).select("id,post_id,created_by,record_date,data,created_at")
    if post_id:
        query = query.eq("post_id", post_id)
    if start:
        query = query.gte("record_date", start.isoformat())
    if end:
        query = query.lte("record_date", end.isoformat())
    return query.order("record_date", desc=True).order("created_at", desc=True).limit(limit).execute().data or []


def count_records(client: Client, code: str, post_id: str | None = None) -> int:
    query = client.table(table_name(code)).select("id", count="exact").limit(1)
    if post_id:
        query = query.eq("post_id", post_id)
    return query.execute().count or 0


def insert_record(client: Client, code: str, values: dict) -> None:
    client.table(table_name(code)).insert(values).execute()


def update_record(client: Client, code: str, record_id: str, post_id: str, values: dict) -> None:
    result = client.table(table_name(code)).update(values).eq("id", record_id).eq("post_id", post_id).execute()
    # Sous RLS, une modification refusée ne lève pas d'erreur : elle n'affecte simplement aucune ligne.
    if not result.data:
        raise PermissionError("Fiche introuvable ou modification non autorisée.")


def delete_record(client: Client, code: str, record_id: str, post_id: str) -> None:
    result = client.table(table_name(code)).delete().eq("id", record_id).eq("post_id", post_id).execute()
    if not result.data:
        raise PermissionError("Fiche introuvable ou suppression non autorisée.")


def list_audit_logs(client: Client, limit: int = 500) -> list[dict]:
    return (
        client.table("audit_logs")
        .select("occurred_at,actor_id,post_id,table_name,record_id,action")
        .order("occurred_at", desc=True)
        .limit(limit)
        .execute()
        .data
        or []
    )


# --- Demandes de suppression (approbation du chef de programme) ---------------------------

_REQUEST_COLUMNS = (
    "id,register_code,record_id,post_id,program_id,requested_by,reason,record_summary,"
    "status,reviewed_by,review_comment,reviewed_at,created_at"
)


def list_deletion_requests(
    client: Client,
    program_id: str | None = None,
    requested_by: str | None = None,
    status: str | None = None,
    limit: int = 500,
) -> list[dict]:
    query = client.table("deletion_requests").select(_REQUEST_COLUMNS)
    if program_id:
        query = query.eq("program_id", program_id)
    if requested_by:
        query = query.eq("requested_by", requested_by)
    if status:
        query = query.eq("status", status)
    return query.order("created_at", desc=True).limit(limit).execute().data or []


def create_deletion_request(client: Client, values: dict) -> None:
    client.table("deletion_requests").insert({**values, "status": "pending"}).execute()


def review_deletion_request(client: Client, request: dict, reviewer_id: str, approve: bool, comment: str) -> None:
    """Approuve (suppression effective de la fiche) ou rejette une demande en attente."""
    # 1. Réserver la demande : seule une demande encore « en attente » peut être traitée.
    result = (
        client.table("deletion_requests")
        .update({
            "status": "approved" if approve else "rejected",
            "reviewed_by": reviewer_id,
            "review_comment": comment or None,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        })
        .eq("id", request["id"])
        .eq("status", "pending")
        .execute()
    )
    if not result.data:
        raise RuntimeError("Cette demande a déjà été traitée.")
    if not approve:
        return
    # 2. Supprimer la fiche ; en cas d'échec, la demande repasse « en attente ».
    try:
        client.table(table_name(request["register_code"])).delete().eq("id", request["record_id"]).execute()
    except Exception:
        client.table("deletion_requests").update(
            {"status": "pending", "reviewed_by": None, "review_comment": None, "reviewed_at": None}
        ).eq("id", request["id"]).execute()
        raise
    client.table("audit_logs").insert({
        "actor_id": reviewer_id,
        "post_id": request.get("post_id"),
        "table_name": table_name(request["register_code"]),
        "record_id": request["record_id"],
        "action": "DELETE_APPROVED",
        "details": {"request_id": request["id"], "requested_by": request.get("requested_by")},
    }).execute()


def sync_program_chefs(client: Client, program_id: str) -> None:
    """Attribue à chaque chef du programme l'ensemble des registres de ce programme."""
    codes = program_register_codes(client, program_id)
    chefs = (
        client.table("profiles").select("id").eq("role", "chef_programme").eq("program_id", program_id)
        .execute().data or []
    )
    for chef in chefs:
        set_user_registers(client, chef["id"], codes)
