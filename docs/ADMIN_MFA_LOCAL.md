# Double authentification et récupération administrateur — serveur local

Fonction optionnelle sur PostgreSQL. Aucun compte existant n'est activé automatiquement.
La connexion d'un compte inscrit nécessite son mot de passe et un code TOTP (6 chiffres,
30 secondes, SHA1). L'heure du serveur doit être synchronisée avec une source fiable.
Les comptes non inscrits fonctionnent comme auparavant.

## Activation par le responsable informatique

Sur la console privée du serveur, après sauvegarde et migration 0026 :

```sh
docker compose --env-file .env.docker -p framatex-local exec web \
  python -m scripts.enroll_admin_mfa --email ADMIN_EMAIL
```

Remplacer ADMIN_EMAIL par l'adresse réelle du compte. Le programme exige le mot de passe
actuel et un code valide de l'application d'authentification avant l'activation. Entrer
manuellement la clé secrète affichée dans l'application (Aegis, FreeOTP, etc.).
Conserver les huit codes de secours hors ligne, séparément du téléphone. Ne jamais
copier les secrets dans des logs, des captures, un email ou un chat. Les sessions
existantes sont révoquées. Attendre le code TOTP suivant pour se connecter.

## Mot de passe oublié

Depuis la connexion, ouvrir « Mot de passe administrateur oublié ? ». Fournir l'adresse,
le code TOTP courant, un code de secours et le nouveau mot de passe. Le code de secours
est consommé une seule fois, le code TOTP ne peut pas être rejoué, toutes les sessions
précédentes sont révoquées. Aucun email n'est nécessaire. Attendre le code TOTP suivant
avant de se reconnecter. En cas de perte du téléphone OU des codes de secours, contacter
l'IT ; pas de contournement public. Le remplacement depuis la console (--replace) exige
le mot de passe actuel et la vérification du nouveau facteur. Si toutes les preuves
sont perdues, une procédure de secours IT authentifiée et documentée hors application
reste nécessaire. Ne jamais contourner les facteurs en éditant la base de production.

## Sécurité et limites

Les secrets TOTP sont chiffrés avec une clé dérivée du secret de session FRAMATEX ;
les codes de secours aléatoires sont stockés sous forme d'empreintes HMAC. Sauvegarder
le fichier de secrets et la base séparément, chiffrés et sous contrôle d'accès.
Changer FRAMATEX_SECRET_KEY sans procédure de rotation rend les facteurs existants
inutilisables. Les essais invalides sont limités par compte dans PostgreSQL.
L'inscription est réservée à la console serveur ; pas d'enrôlement libre dans le navigateur.
Le MFA n'est pas obligatoire sur les comptes non inscrits. La politique de généralisation,
la récupération si téléphone et codes sont perdus, et la rotation de la clé maîtresse
doivent être validées avec l'IT. Tester la restauration de sauvegarde avec MFA activé
avant livraison. Les scripts d'import automatisé doivent fournir un OTP pour un
administrateur inscrit ; lancer la recette de peuplement avant l'activation ou adapter
son authentification. Aucun code TOTP ne doit figurer dans les arguments CLI.
