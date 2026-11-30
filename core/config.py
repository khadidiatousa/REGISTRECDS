"""Configuration centrale de l'application (variables d'environnement et constantes)."""
import os

from dotenv import load_dotenv

load_dotenv()

APP_NAME = "Registres numériques de santé"
APP_ICON = "🩺"

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

# Rôles applicatifs : code technique -> libellé affiché.
ROLES = {
    "admin": "Administrateur",
    "chef_programme": "Chef de programme",
    "chef_poste": "Chef de structure (poste / centre)",
    "agent_programme": "Agent de programme",
}
ROLES_NEEDING_POST = ("chef_poste", "agent_programme")
ROLES_NEEDING_PROGRAM = ("chef_programme", "agent_programme")

# Types de structures sanitaires (table « posts »).
FACILITY_TYPES = {
    "poste": "Poste de santé",
    "centre": "Centre de santé",
}

MIN_PASSWORD_LENGTH = 8
MAX_RECORDS_DISPLAYED = 5000
NONE_LABEL = "— Aucun —"
