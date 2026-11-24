# Liste de vérification avant production

- [ ] Exécuter `python initialisation.py` sur un projet Supabase de test, pas sur des données réelles.
- [ ] Vérifier que les 11 tables `reg_*`, leurs politiques RLS, déclencheurs et la table `audit_logs` existent.
- [ ] Se connecter en admin, créer deux programmes, deux postes et un compte de chaque rôle.
- [ ] Vérifier qu'un agent du poste A ne peut ni lire ni modifier les fiches du poste B, même par appel API direct.
- [ ] Vérifier qu'un agent ne peut pas accéder à un registre non rattaché à son programme.
- [ ] Vérifier qu'un agent ne peut ni s'attribuer un rôle ni ajouter des droits de registre.
- [ ] Vérifier qu'une modification ne peut pas changer l'auteur ou le poste d'une fiche.
- [ ] Vérifier que les opérations apparaissent dans le journal d'audit.
- [ ] Tester l'expiration et le renouvellement de session (laisser l'application ouverte plus d'une heure).
- [ ] Vérifier les règles d'export CSV.
- [ ] Vérifier les sauvegardes et une restauration réelle.
- [ ] Faire valider tous les champs et règles par les responsables des registres.
- [ ] Faire une revue indépendante de sécurité et conformité pour les données de santé au Sénégal.
