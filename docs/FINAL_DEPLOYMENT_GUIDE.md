# Guide de déploiement FRAMATEX — serveur local

**Déploiement définitif : [Docker Compose](DOCKER_LOCAL_DEPLOYMENT.md).** Les instructions Windows natives ci-dessous restent destinées aux installations existantes en transition.

Le déploiement cible est un serveur local dans le réseau de l'entreprise. Le
stockage documentaire, PostgreSQL, les workers et l'inférence IA restent sur
ce serveur. Les anciens modes d'hébergement sont conservés uniquement pour
compatibilité historique et ne sont plus la cible du déploiement.

## Installation et démarrage

1. Installer Python 3.11+, PostgreSQL 17 et Tesseract sur le serveur.
2. Copier `.env.example` vers `.env` uniquement pour une installation neuve.
   Pour une installation existante, conserver son fichier, sa base et son
   répertoire documentaire. Ne jamais écraser les secrets.
3. Configurer `FRAMATEX_PG_*`, un chemin de stockage absolu propre au serveur,
   et `FRAMATEX_STORAGE_BACKEND=local`. La procédure Windows construit
   `DATABASE_URL` et exécute les migrations contrôlées.
4. Exécuter `.\scripts\start_windows.cmd`. Le superviseur lance le web et
   le worker email, et l'indexeur si explicitement activé. Garder ce processus
   actif; pour un serveur définitif, prévoir un compte de service et un
   démarrage automatique au redémarrage Windows.
5. Vérifier `/api/health`, les journaux de chaque worker et une sauvegarde
   restaurable.

## Accès depuis le réseau local

Le défaut `FRAMATEX_BIND_HOST=127.0.0.1` limite l'accès au serveur lui-même.
Pour un réseau privé autorisé, `FRAMATEX_BIND_HOST=0.0.0.0` permet l'accès
depuis les autres postes via l'adresse IP privée du serveur. Ne pas rediriger
le port du routeur vers Internet. Limiter le pare-feu au sous-réseau autorisé,
configurer HTTPS via un reverse proxy local et `FRAMATEX_COOKIE_SECURE=1`
derrière HTTPS. PostgreSQL et Ollama restent sur la boucle locale. Si un
portail client public est ultérieurement requis, isoler son accès par un
proxy/DMZ avec revue de sécurité; ne pas exposer le back-office.

## Messagerie réelle

Les mails sortants nécessitent un fournisseur autorisé (SMTP ou Gmail API)
et une connexion sortante. Cela ne nécessite aucun hébergement web externe.
La simulation reste le mode sûr par défaut. Le mode -Demo force simulation.

- Configurer le fournisseur dans le .env du serveur. Ne jamais versionner
  de mot de passe ou de refresh token.
- Pour Gmail API, voir [GMAIL_API_OAUTH.md](GMAIL_API_OAUTH.md).
- Démarrer le superviseur et lancer, depuis la racine du dépôt :
  ` .\.venv\Scripts\python.exe -m scripts.diagnose_local_email --check-provider`
  (sans le premier espace). Ce diagnostic ne modifie pas la base et n'envoie
  pas de mail; il affiche seulement les noms des réglages absents, les
  états et les compteurs.
- Tester une adresse contrôlée en mode `test_real`, puis autoriser
  explicitement les règles métier individuelles et l'interrupteur global.
  Vérifier la réception avant `real`. Ne jamais réexpédier un état incertain
  sans vérification de la boîte envoyée du fournisseur.

## IA locale

Installer Ollama sur le même serveur. Désactiver les fonctionnalités cloud
dans sa configuration (`OLLAMA_NO_CLOUD=1`, puis redémarrer son service).
Installer par exemple `ollama pull qwen2.5:3b` en fonction de la mémoire et
des performances du matériel. Configurer `FRAMATEX_ASSIST_PROVIDER=ollama`,
`FRAMATEX_OLLAMA_MODEL=qwen2.5:3b` et `FRAMATEX_OLLAMA_PORT=11434`.
Le chatbot conserve les schémas de réponse validés et les contrôles de droits.
En cas d'échec, seules les règles locales restent utilisées; pas de repli
vers Gemini. La seconde lecture multimodale Gemini est désactivée dans
le démarrage local. L'OCR local reste disponible.

## Recette et exploitation

Créer une base et un stockage dédiés à la recette. Ne jamais utiliser
la base définitive pour les tests automatisés. Vérifier les migrations,
les permissions internes et client, le LAN, les sauvegardes, les workers,
les files email/OCR et les limites de ressources. Contrôler le heartbeat
du worker mail et la réception réelle d'un message autorisé.
