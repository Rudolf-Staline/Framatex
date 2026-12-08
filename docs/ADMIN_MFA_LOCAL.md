# Récupération administrateur à double vérification — serveur local

Fonction optionnelle sur PostgreSQL. Aucun compte existant n'est activé automatiquement.
La connexion ordinaire reste exclusivement par email et mot de passe, y compris pour les administrateurs inscrits. Le code TOTP (6 chiffres, 30 secondes, SHA1) est exigé uniquement lors de la récupération, avec un code de secours indépendant. L'heure du serveur doit être synchronisée.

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
existantes sont révoquées. Reconnectez-vous normalement avec votre mot de passe.

## Mot de passe oublié

Depuis la connexion, ouvrir « Mot de passe administrateur oublié ? ». Fournir l'adresse,
le code TOTP courant, un code de secours et le nouveau mot de passe. Le code de secours
est consommé une seule fois, le code TOTP ne peut pas être rejoué, toutes les sessions
précédentes sont révoquées. Aucun email n'est nécessaire. Reconnectez-vous avec le nouveau mot de passe, sans code TOTP. En cas de perte du téléphone OU des codes de secours, contacter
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
Il ne s'agit pas d'un MFA de connexion : le vol du mot de passe reste un risque. La récupération si téléphone et codes sont perdus et la rotation de la clé maîtresse
doivent être validées avec l'IT. Tester la restauration de sauvegarde avec MFA activé
avant livraison. Les scripts d'import continuent de fonctionner avec email et mot de passe. Aucun code TOTP ne doit figurer dans les arguments CLI.
