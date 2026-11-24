# Registres numériques de santé

Application Streamlit + Supabase pour la saisie et le suivi des registres des postes de santé
(11 registres basés sur les modèles Sénégal 2018 : consultation générale, CPN, CPoN, accouchements, PF,
enfants malades 0–14 ans, enfants sains 0–59 mois, CREN, décès, laboratoire, hospitalisation).

## Rôles

| Rôle | Affectation requise | Droits |
|---|---|---|
| Administrateur | — | Gère programmes, postes, comptes ; consulte tous les registres (lecture seule) et le journal d'audit. |
| Chef de programme | Programme | Consulte les registres de son programme dans tous les postes (lecture seule). |
| Chef de poste | Poste | Consulte tous les registres de son poste (lecture seule). |
| Agent de programme | Poste + programme + registres | Saisit, modifie et supprime les fiches de son poste, pour les registres attribués **et** rattachés à son programme. |

## Structure

```
app.py                  Point d'entrée : connexion et routage selon le rôle
core/
  config.py             Variables d'environnement et constantes
  auth.py               Clients Supabase, session, contrôle des rôles
  repository.py         Requêtes de données
  forms.py              Génération des formulaires à partir des définitions
  registres.py          Vues de consultation et de saisie
  ui.py                 Composants d'interface communs
views/                  Un espace par rôle (admin, chef_programme, chef_poste, agent)
register_definitions.py Définition des champs des 11 registres
initialisation.py       Création / mise à jour du schéma, RLS, audit et compte admin
.streamlit/config.toml  Thème et options Streamlit
```

## Installation (Windows / PowerShell)

1. Créer et activer l'environnement (Python 3.11 à 3.13) :
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
2. Copier `.env.example` vers `.env` et renseigner :
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (Supabase › Project Settings › API) ;
   - `SUPABASE_DB_URL` (Supabase › Project Settings › Database › Connection string URI) ;
   - `ADMIN_EMAIL`, `ADMIN_PASSWORD` (14 caractères minimum), `ADMIN_NAME`.
3. Initialiser la base (idempotent, à relancer après chaque mise à jour du code) :
   ```powershell
   python initialisation.py
   ```
4. Lancer l'application puis ouvrir http://localhost:8501 :
   ```powershell
   python -m streamlit run app.py
   ```

## Premier usage

1. Se connecter avec le compte administrateur.
2. Créer les **programmes** et leur rattacher des registres.
3. Créer les **postes de santé**.
4. Créer les **comptes** : rôle, poste, programme et, pour les agents, registres attribués.

## Sécurité

- Les agents utilisent la clé ANON + leur jeton : toutes leurs opérations passent par les politiques RLS.
- La clé `SUPABASE_SERVICE_ROLE_KEY` contourne le RLS ; elle n'est utilisée que côté serveur Streamlit
  (administration et consultations des chefs) et ne doit jamais être publiée.
- Un déclencheur empêche de modifier l'auteur, le poste ou la date de création d'une fiche.
- Chaque création, modification et suppression de fiche est tracée dans `audit_logs` (sans données médicales).
- Ne jamais versionner `.env`. Voir [TESTS_AVANT_PRODUCTION.md](TESTS_AVANT_PRODUCTION.md) avant toute donnée réelle.

## Note de migration

`initialisation.py` reprend les tables existantes (`posts`, `profiles`, `user_register_access`, `reg_<code>`),
supprime les anciennes politiques des tables de registres et installe les nouvelles. Les anciens scripts
`bootstrap.py` / `schema.sql` (modèle admin/agent) sont retirés : ne plus les exécuter.
