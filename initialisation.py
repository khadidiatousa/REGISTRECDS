"""Initialisation / mise à jour du schéma Supabase et du compte administrateur.

À exécuter depuis un poste de confiance : python initialisation.py (idempotent).
"""
import os
import re
import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv
from supabase import create_client
from register_definitions import REGISTERS

load_dotenv(override=True)

DATABASE_URL = os.getenv("SUPABASE_DB_URL")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
ADMIN_NAME = os.getenv("ADMIN_NAME", "Administrateur général")

ROLES = ("admin", "chef_programme", "chef_poste", "agent_programme")

def verifier_configuration():
    variables = {
        "SUPABASE_DB_URL": DATABASE_URL,
        "SUPABASE_URL": SUPABASE_URL,
        "SUPABASE_SERVICE_ROLE_KEY": SUPABASE_KEY,
        "ADMIN_EMAIL": ADMIN_EMAIL,
        "ADMIN_PASSWORD": ADMIN_PASSWORD,
    }
    missing = [name for name, value in variables.items() if not value]
    if missing:
        raise RuntimeError("Variables manquantes dans .env : " + ", ".join(missing))
    if not REGISTERS:
        raise RuntimeError("Aucun registre trouvé dans register_definitions.py.")
    for code in REGISTERS:
        if not re.fullmatch(r"[a-z0-9_]+", code):
            raise ValueError(f"Code de registre invalide : {code}")

def initialiser_tables():
    verifier_configuration()
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE EXTENSION IF NOT EXISTS pgcrypto;

                CREATE TABLE IF NOT EXISTS public.posts (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    name TEXT NOT NULL UNIQUE,
                    address TEXT,
                    district TEXT,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                ALTER TABLE public.posts ADD COLUMN IF NOT EXISTS address TEXT;
                ALTER TABLE public.posts ADD COLUMN IF NOT EXISTS district TEXT;
                ALTER TABLE public.posts ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
                -- Type de structure sanitaire : poste de santé ou centre de santé.
                ALTER TABLE public.posts ADD COLUMN IF NOT EXISTS type TEXT NOT NULL DEFAULT 'poste';
                ALTER TABLE public.posts DROP CONSTRAINT IF EXISTS posts_type_check;
                ALTER TABLE public.posts ADD CONSTRAINT posts_type_check CHECK (type IN ('poste', 'centre'));

                CREATE TABLE IF NOT EXISTS public.programs (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    name TEXT NOT NULL UNIQUE,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );

                CREATE TABLE IF NOT EXISTS public.profiles (
                    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
                    display_name TEXT,
                    role TEXT NOT NULL DEFAULT 'agent_programme',
                    post_id UUID REFERENCES public.posts(id) ON DELETE SET NULL,
                    program_id UUID REFERENCES public.programs(id) ON DELETE SET NULL,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
                ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS program_id UUID REFERENCES public.programs(id) ON DELETE SET NULL;
                -- Mot de passe provisoire : changement obligatoire à la première connexion.
                ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE;
                UPDATE public.profiles p SET must_change_password = TRUE
                FROM auth.users u
                WHERE u.id = p.id AND u.last_sign_in_at IS NULL AND p.role <> 'admin';
                ALTER TABLE public.profiles ALTER COLUMN role SET DEFAULT 'agent_programme';

                -- Supprime l'ancienne contrainte role (qui n'acceptait que admin/agent).
                DO $$
                DECLARE c RECORD;
                BEGIN
                    FOR c IN
                        SELECT conname
                        FROM pg_constraint
                        WHERE conrelid = 'public.profiles'::regclass
                          AND contype = 'c'
                          AND pg_get_constraintdef(oid) ILIKE '%role%'
                    LOOP
                        EXECUTE format('ALTER TABLE public.profiles DROP CONSTRAINT %I', c.conname);
                    END LOOP;
                END $$;

                UPDATE public.profiles SET role = 'agent_programme' WHERE role = 'agent';
                ALTER TABLE public.profiles
                    ADD CONSTRAINT profiles_role_hierarchy_check
                    CHECK (role IN ('admin','chef_programme','chef_poste','agent_programme'));

                CREATE TABLE IF NOT EXISTS public.user_register_access (
                    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
                    register_code TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (user_id, register_code)
                );

                CREATE TABLE IF NOT EXISTS public.program_register_access (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    program_id UUID NOT NULL REFERENCES public.programs(id) ON DELETE CASCADE,
                    register_code TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    UNIQUE(program_id, register_code)
                );

                -- Un chef de programme dispose de tous les registres de son programme.
                DELETE FROM public.user_register_access ura
                USING public.profiles p
                WHERE ura.user_id = p.id AND p.role = 'chef_programme'
                  AND NOT EXISTS (
                      SELECT 1 FROM public.program_register_access pra
                      WHERE pra.program_id = p.program_id AND pra.register_code = ura.register_code
                  );
                INSERT INTO public.user_register_access (user_id, register_code)
                SELECT p.id, pra.register_code
                FROM public.profiles p
                JOIN public.program_register_access pra ON pra.program_id = p.program_id
                WHERE p.role = 'chef_programme'
                ON CONFLICT DO NOTHING;

                CREATE OR REPLACE FUNCTION public.current_user_post_id()
                RETURNS UUID LANGUAGE SQL STABLE SECURITY DEFINER
                SET search_path = public
                AS $$
                    SELECT post_id FROM public.profiles
                    WHERE id = auth.uid() AND is_active = TRUE
                    LIMIT 1;
                $$;

                CREATE OR REPLACE FUNCTION public.current_user_program_id()
                RETURNS UUID LANGUAGE SQL STABLE SECURITY DEFINER
                SET search_path = public
                AS $$
                    SELECT program_id FROM public.profiles
                    WHERE id = auth.uid() AND is_active = TRUE
                    LIMIT 1;
                $$;

                CREATE OR REPLACE FUNCTION public.current_user_role()
                RETURNS TEXT LANGUAGE SQL STABLE SECURITY DEFINER
                SET search_path = public
                AS $$
                    SELECT role FROM public.profiles
                    WHERE id = auth.uid() AND is_active = TRUE
                    LIMIT 1;
                $$;

                CREATE OR REPLACE FUNCTION public.user_has_register_access(p_code TEXT)
                RETURNS BOOLEAN LANGUAGE SQL STABLE SECURITY DEFINER
                SET search_path = public
                AS $$
                    SELECT
                        public.current_user_role() = 'agent_programme'
                        AND EXISTS (
                            SELECT 1 FROM public.user_register_access ura
                            WHERE ura.user_id = auth.uid()
                              AND ura.register_code = p_code
                        )
                        AND EXISTS (
                            SELECT 1 FROM public.program_register_access pra
                            WHERE pra.program_id = public.current_user_program_id()
                              AND pra.register_code = p_code
                        );
                $$;

                ALTER TABLE public.posts ENABLE ROW LEVEL SECURITY;
                ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
                ALTER TABLE public.user_register_access ENABLE ROW LEVEL SECURITY;
                ALTER TABLE public.programs ENABLE ROW LEVEL SECURITY;
                ALTER TABLE public.program_register_access ENABLE ROW LEVEL SECURITY;

                DROP POLICY IF EXISTS profiles_select_own ON public.profiles;
                CREATE POLICY profiles_select_own ON public.profiles
                    FOR SELECT TO authenticated USING (auth.uid() = id);

                DROP POLICY IF EXISTS access_select_own ON public.user_register_access;
                CREATE POLICY access_select_own ON public.user_register_access
                    FOR SELECT TO authenticated USING (user_id = auth.uid());

                REVOKE ALL ON public.programs FROM anon, authenticated;
                REVOKE ALL ON public.program_register_access FROM anon, authenticated;
                GRANT ALL ON public.programs TO service_role;
                GRANT ALL ON public.program_register_access TO service_role;
                GRANT SELECT ON public.profiles TO authenticated;
                GRANT SELECT ON public.user_register_access TO authenticated;
                GRANT ALL ON public.posts TO service_role;
                GRANT ALL ON public.profiles TO service_role;
                GRANT ALL ON public.user_register_access TO service_role;
                GRANT ALL ON public.programs TO service_role;
                GRANT ALL ON public.program_register_access TO service_role;
                GRANT EXECUTE ON FUNCTION public.current_user_post_id() TO authenticated;
                GRANT EXECUTE ON FUNCTION public.current_user_program_id() TO authenticated;
                GRANT EXECUTE ON FUNCTION public.current_user_role() TO authenticated;
                GRANT EXECUTE ON FUNCTION public.user_has_register_access(TEXT) TO authenticated;

                -- Journal d'audit : qui a fait quoi, sans copier le contenu médical.
                CREATE TABLE IF NOT EXISTS public.audit_logs (
                    id BIGSERIAL PRIMARY KEY,
                    actor_id UUID,
                    post_id UUID,
                    table_name TEXT NOT NULL,
                    record_id UUID,
                    action TEXT NOT NULL,
                    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    details JSONB NOT NULL DEFAULT '{}'::jsonb
                );
                CREATE INDEX IF NOT EXISTS audit_logs_occurred_at_idx ON public.audit_logs (occurred_at DESC);
                ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
                DROP POLICY IF EXISTS audit_admin_read ON public.audit_logs;
                REVOKE ALL ON public.audit_logs FROM anon, authenticated;
                GRANT ALL ON public.audit_logs TO service_role;
                GRANT USAGE, SELECT ON SEQUENCE public.audit_logs_id_seq TO service_role;

                CREATE OR REPLACE FUNCTION public.log_register_change()
                RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
                AS $$
                DECLARE rid UUID; pid UUID;
                BEGIN
                    IF TG_OP = 'DELETE' THEN rid := OLD.id; pid := OLD.post_id;
                    ELSE rid := NEW.id; pid := NEW.post_id; END IF;
                    INSERT INTO public.audit_logs (actor_id, post_id, table_name, record_id, action)
                    VALUES ((SELECT auth.uid()), pid, TG_TABLE_NAME, rid, TG_OP);
                    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
                    RETURN NEW;
                END;
                $$;

                -- Demandes de suppression de fiches, soumises à l'approbation du chef de programme.
                CREATE TABLE IF NOT EXISTS public.deletion_requests (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    register_code TEXT NOT NULL,
                    record_id UUID NOT NULL,
                    post_id UUID REFERENCES public.posts(id) ON DELETE SET NULL,
                    program_id UUID REFERENCES public.programs(id) ON DELETE CASCADE,
                    requested_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
                    reason TEXT NOT NULL,
                    record_summary TEXT,
                    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
                    reviewed_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
                    review_comment TEXT,
                    reviewed_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                CREATE UNIQUE INDEX IF NOT EXISTS deletion_requests_one_pending
                    ON public.deletion_requests (register_code, record_id) WHERE status = 'pending';
                CREATE INDEX IF NOT EXISTS deletion_requests_program_status
                    ON public.deletion_requests (program_id, status);
                ALTER TABLE public.deletion_requests ENABLE ROW LEVEL SECURITY;
                REVOKE ALL ON public.deletion_requests FROM anon, authenticated;
                GRANT ALL ON public.deletion_requests TO service_role;

                -- Empêche de réattribuer une fiche (auteur, poste, date de création) lors d'une modification.
                CREATE OR REPLACE FUNCTION public.protect_register_row()
                RETURNS TRIGGER LANGUAGE plpgsql SET search_path = ''
                AS $$
                BEGIN
                    NEW.created_by := OLD.created_by;
                    NEW.post_id := OLD.post_id;
                    NEW.created_at := OLD.created_at;
                    NEW.updated_at := now();
                    RETURN NEW;
                END;
                $$;
            """)

            for code in REGISTERS:
                table_name = "reg_" + code
                cursor.execute(sql.SQL("""
                    CREATE TABLE IF NOT EXISTS public.{} (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        post_id UUID NOT NULL REFERENCES public.posts(id),
                        created_by UUID NOT NULL REFERENCES auth.users(id),
                        record_date DATE NOT NULL,
                        data JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    );
                """).format(sql.Identifier(table_name)))

                ident = sql.Identifier(table_name)
                cursor.execute(sql.SQL("""
                    ALTER TABLE public.{t} ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
                    CREATE INDEX IF NOT EXISTS {idx} ON public.{t} (post_id, record_date DESC);
                    DROP TRIGGER IF EXISTS {protect} ON public.{t};
                    CREATE TRIGGER {protect} BEFORE UPDATE ON public.{t}
                        FOR EACH ROW EXECUTE FUNCTION public.protect_register_row();
                    DROP TRIGGER IF EXISTS {audit} ON public.{t};
                    CREATE TRIGGER {audit} AFTER INSERT OR UPDATE OR DELETE ON public.{t}
                        FOR EACH ROW EXECUTE FUNCTION public.log_register_change();
                """).format(
                    t=ident,
                    idx=sql.Identifier(table_name + "_post_date_idx"),
                    protect=sql.Identifier("protect_" + table_name),
                    audit=sql.Identifier("audit_" + table_name),
                ))

                cursor.execute(sql.SQL("ALTER TABLE public.{} ENABLE ROW LEVEL SECURITY;").format(ident))

                # Supprime toutes les anciennes politiques de cette table :
                # PostgreSQL combine les politiques permissives avec OR.
                # Garder une ancienne politique pourrait donc élargir les accès.
                cursor.execute("""
                    SELECT policyname
                    FROM pg_policies
                    WHERE schemaname = 'public' AND tablename = %s;
                """, (table_name,))
                old_policies = [row[0] for row in cursor.fetchall()]
                for old_policy in old_policies:
                    cursor.execute(sql.SQL("DROP POLICY IF EXISTS {} ON public.{};").format(
                        sql.Identifier(old_policy), sql.Identifier(table_name)
                    ))

                cursor.execute(sql.SQL("""
                    CREATE POLICY register_select_agent ON public.{}
                    FOR SELECT TO authenticated
                    USING (
                        public.current_user_role() = 'agent_programme'
                        AND post_id = public.current_user_post_id()
                        AND public.user_has_register_access({})
                    );
                """).format(sql.Identifier(table_name), sql.Literal(code)))

                cursor.execute(sql.SQL("""
                    CREATE POLICY register_insert_agent ON public.{}
                    FOR INSERT TO authenticated
                    WITH CHECK (
                        public.current_user_role() = 'agent_programme'
                        AND created_by = auth.uid()
                        AND post_id = public.current_user_post_id()
                        AND public.user_has_register_access({})
                    );
                """).format(sql.Identifier(table_name), sql.Literal(code)))

                cursor.execute(sql.SQL("""
                    CREATE POLICY register_update_agent ON public.{}
                    FOR UPDATE TO authenticated
                    USING (
                        public.current_user_role() = 'agent_programme'
                        AND post_id = public.current_user_post_id()
                        AND public.user_has_register_access({})
                    )
                    WITH CHECK (
                        public.current_user_role() = 'agent_programme'
                        AND post_id = public.current_user_post_id()
                        AND public.user_has_register_access({})
                    );
                """).format(sql.Identifier(table_name), sql.Literal(code), sql.Literal(code)))

                # Pas de politique DELETE : un agent ne supprime jamais directement une fiche.
                # La suppression passe par une demande approuvée par le chef de programme.
                cursor.execute(sql.SQL("""
                    REVOKE DELETE ON public.{} FROM authenticated;
                    GRANT SELECT, INSERT, UPDATE ON public.{} TO authenticated;
                    GRANT ALL ON public.{} TO service_role;
                """).format(sql.Identifier(table_name), sql.Identifier(table_name), sql.Identifier(table_name)))

                print(f"Table et politiques configurées : {table_name}")

            cursor.execute("NOTIFY pgrst, 'reload schema';")

    print("Tables principales et hiérarchie créées/mises à jour.")
    print("Politiques RLS des agents, journal d'audit et protections configurés.")

def trouver_utilisateur(sb, email):
    """Recherche un compte Auth par e-mail en parcourant toutes les pages."""
    email = email.strip().lower()
    page = 1
    while True:
        users = sb.auth.admin.list_users(page=page, per_page=1000)
        for user in users:
            if (user.email or "").lower() == email:
                return user
        if len(users) < 1000:
            return None
        page += 1


def creer_administrateur():
    verifier_configuration()
    sb = create_client(SUPABASE_URL, SUPABASE_KEY)
    existing = trouver_utilisateur(sb, ADMIN_EMAIL)
    if existing:
        user_id = existing.id
        print("Compte administrateur Auth déjà existant.")
    else:
        if len(ADMIN_PASSWORD) < 8:
            raise RuntimeError("ADMIN_PASSWORD doit contenir au moins 8 caractères pour créer le compte.")
        result = sb.auth.admin.create_user({
            "email": ADMIN_EMAIL.strip().lower(),
            "password": ADMIN_PASSWORD,
            "email_confirm": True,
            "user_metadata": {"display_name": ADMIN_NAME},
        })
        user_id = result.user.id
        print("Compte administrateur Auth créé.")

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO public.profiles (id, display_name, role, post_id, program_id, is_active)
                VALUES (%s, %s, 'admin', NULL, NULL, TRUE)
                ON CONFLICT (id) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    role = 'admin',
                    post_id = NULL,
                    program_id = NULL,
                    is_active = TRUE;
            """, (user_id, ADMIN_NAME))
            cursor.execute("NOTIFY pgrst, 'reload schema';")
    print("Profil ADMIN créé ou mis à jour.")
    print("Adresse :", ADMIN_EMAIL)
    print("Rôle : ADMIN")
    print("Statut : actif")

if __name__ == "__main__":
    print("===================================")
    print("INITIALISATION REGISTRES SANTE")
    print("===================================")
    initialiser_tables()
    creer_administrateur()
    print("INITIALISATION TERMINÉE AVEC SUCCÈS")
