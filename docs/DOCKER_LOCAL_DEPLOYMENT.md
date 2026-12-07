# FRAMATEX · Installation Docker Compose sur site

Cible : serveur Linux dédié dans le réseau privé Framatex (Ubuntu Server LTS
recommandé). Aucun compte Vercel/Supabase, aucun Docker Desktop sur le serveur,
aucun Kubernetes. Windows natif reste un chemin de transition uniquement.
Docker Engine et le plugin Compose v2 récents sont requis. Le serveur n'a pas
besoin d'un GPU pour FastAPI, PostgreSQL ou Tesseract ; Ollama peut fonctionner
sur CPU avec un modèle modeste, mais sa latence doit être mesurée.

## 1. Préparer le serveur

Faire installer Docker Engine, Compose v2, Git, Python 3, curl et util-linux
par l'administrateur. Réserver une adresse IP privée stable, une entrée DNS
interne et un disque de sauvegarde distinct. L'accès Docker équivaut à des
privilèges root : ne pas ajouter les collaborateurs au groupe docker.
Ne publier ni PostgreSQL, ni Ollama, ni FastAPI directement sur le LAN.

Depuis la racine du dépôt :

```sh
python3 scripts/init-docker-env.py
chmod 600 .env.docker
```

Modifier le fichier privé (ne jamais le copier sur GitHub) :
- FRAMATEX_HOST : nom DNS interne choisi par l'IT ;
- FRAMATEX_LAN_IP : adresse privée du serveur, 127.0.0.1 par défaut ;
- FRAMATEX_HTTPS_PORT : 443 par défaut ;
- mot de passe PostgreSQL et clés aléatoires générées : conserver ;
- si le réseau Docker 172.30.90.0/24 entre en conflit, ajuster le sous-réseau,
  la plage d'allocation et l'IP du proxy dans la configuration.
Pour un test sur le serveur lui-même, faire résoudre framatex.lan vers
127.0.0.1 localement. Pour le LAN, utiliser le vrai DNS interne.

```sh
docker compose --env-file .env.docker -p framatex config -q
docker compose --env-file .env.docker -p framatex up -d --build --wait
docker compose --env-file .env.docker -p framatex ps
```

La migration Alembic doit réussir avant FastAPI, et les workers attendent
le web. Une erreur de migration bloque le démarrage plutôt que de démarrer
sur un schéma incompatible. Ne pas lancer plusieurs migrations à la main.
Les données survivent à une recréation de conteneur. Ne jamais utiliser
`docker compose down -v` sur le projet définitif.

## 2. HTTPS et premier administrateur

Caddy crée une autorité de certification locale. Exporter son certificat
public (jamais sa clé privée) depuis le conteneur :

```sh
docker compose --env-file .env.docker -p framatex cp proxy:/data/caddy/pki/authorities/local/root.crt ./framatex-root.crt
```

L'IT doit installer ce certificat comme autorité de confiance sur les
postes gérés et vérifier l'empreinte. Ne pas contourner les avertissements
TLS. Pour un certificat d'entreprise déjà disponible, adapter le Caddyfile
et monter le certificat et la clé en lecture seule. Ne publier aucun port
sur le routeur vers Internet ; limiter le pare-feu au LAN/VLAN autorisé
(et vérifier les règles Docker/DOCKER-USER, pas seulement UFW).

Ouvrir https://<nom-dns-interne>/setup sur une installation neuve.
Saisir le secret FRAMATEX_SETUP_SECRET (dans le fichier local) et créer le
premier administrateur. Retirer ensuite ce secret du fichier et recréer
le web avec `docker compose --env-file .env.docker -p framatex up -d web`.
Une installation non vide refuse /setup. Le portail client n'est pas
exposé à Internet par défaut.

## 3. IA et OCR

Le service Ollama est privé et OLLAMA_NO_CLOUD=1. Installer le modèle
choisi, par exemple :

```sh
docker compose --env-file .env.docker -p framatex exec ollama ollama pull qwen2.5:3b
docker compose --env-file .env.docker -p framatex exec ollama ollama list
```

Le modèle et le port doivent correspondre à la configuration. Le moteur
de règles reste fonctionnel sans modèle ; aucun repli vers Gemini.
Tesseract fra+eng est inclus dans l'image. PaddleOCR n'est pas installé dans
cette première image : il nécessitera une image dédiée et une recette
de mémoire/performance. L'indexation sémantique est facultative ; après
installation de bge-m3, activation de vector et configuration de
FRAMATEX_DOCUMENT_EMBEDDINGS_URL=http://ollama:11434, réindexer
dans une fenêtre de maintenance avec le worker OCR arrêté.

## 4. Messagerie

Par défaut simulation, pas d'envoi externe. Configurer les secrets SMTP
ou Gmail API dans .env.docker. Passer d'abord à test_real avec une liste
de destinataires autorisés. Vérifier le fournisseur et une réception
réelle. Activer ensuite uniquement les règles nécessaires et l'interrupteur
global. Les changements de configuration exigent de recréer web et email.

```sh
docker compose --env-file .env.docker -p framatex up -d web email
docker compose --env-file .env.docker -p framatex exec email python -m scripts.diagnose_local_email --check-provider
docker compose --env-file .env.docker -p framatex logs --tail 100 email
```

Ne pas renvoyer les emails en état uncertain sans contrôle de la boîte
d'envoi. Les envois vers des destinataires externes nécessitent toujours
le fournisseur SMTP/Gmail et une connexion sortante autorisée.

## 5. Sauvegarder, restaurer, mettre à jour

```sh
bash scripts/docker-backup.sh /mnt/backup/framatex
bash scripts/docker-update.sh /mnt/backup/framatex
```

Ces scripts suspendent les services qui écrivent, réalisent un pg_dump
au format personnalisé et une archive du volume documentaire, vérifient
les archives et calculent les SHA-256. Ils conservent toutes les sauvegardes
par défaut : prévoir rétention, chiffrement, copie hors serveur et alertes
de capacité. Sauvegarder séparément, chiffrés, .env.docker et l'autorité
Caddy (volume proxy_data), en plus des données ; les modèles se téléchargent
à nouveau. Le secret de session et les secrets SMTP sont sensibles.
Une sauvegarde n'est validée qu'après exercice de restauration.

Pour restaurer sans écraser les données existantes, créer un nouveau
fichier avec init-docker-env.py --output .env.docker.restore puis forcer
FRAMATEX_EMAIL_MODE=simulation, FRAMATEX_EMAIL_AUTOMATION_ENABLED=0 et
FRAMATEX_EMAIL_WORKER_ENABLED=0. Restaurer sur un projet neuf :

```sh
bash scripts/docker-restore.sh /mnt/backup/framatex/framatex-YYYYMMDDTHHMMSSZ framatex-restore-test .env.docker.restore
```

Le script restaure les données puis laisse le web et les workers arrêtés.
Tester sur un réseau isolé (ports, sous-réseaux, DNS et certificat différents)
avant toute promotion. Le fichier privé doit être ajusté par l'administrateur
pour retrouver les secrets et URL nécessaires. Ne pas restaurer sur un projet
existant et ne pas réactiver les envois réels avant contrôle des files.
Pour les migrations depuis Windows natif : arrêter tous les écrivains,
exporter PostgreSQL 17 avec pg_dump -Fc --no-owner --no-privileges,
archiver la totalité du répertoire FRAMATEX_DATA_DIR (chemins relatifs),
calculer les empreintes SHA-256 au format attendu par docker-restore.sh.
Effectuer une répétition avec copie anonymisée. Vérifier les comptes,
versions documentaires, pièces jointes, permissions, empreintes et
migrations ; basculer l'accès seulement après recette, conserver l'ancien
serveur intact. Pour un ancien schéma PostgreSQL non public, ne pas
importer sans une migration de schéma spécifique validée.

Le script de mise à jour construit l'image, prend une sauvegarde cohérente,
laisse les écrivains arrêtés jusqu'à la migration puis démarre les nouveaux
services. En cas d'échec, ne pas rétrograder la base aveuglément : restaurer
la version et les données correspondantes dans un nouveau projet.
Pour la livraison finale, épingler les images externes par digest et
geler les dépendances Python après recette (les tags actuels restent
configurables et ne constituent pas un verrou reproductible au bit près).

## 6. Développement et recette

```sh
python3 scripts/init-docker-env.py --output .env.docker.dev
FRAMATEX_ENV_FILE=.env.docker.dev docker compose --env-file .env.docker.dev -p framatex-dev -f compose.yaml -f compose.dev.yaml up -d --build web email ocr
```

Le web dev écoute sur 127.0.0.1:8000, mail forcé en simulation. Le projet
et ses volumes sont séparés. Si production tourne simultanément, utiliser
un autre sous-réseau frontend et IP proxy (et port dev distinct si besoin).
La recette automatique utilise un projet jetable :

```sh
bash scripts/docker-smoke.sh
```

Elle valide le modèle Compose, la construction, PostgreSQL/migrations,
les health checks et HTTP en simulation. Compléter avant mise en service
par une recette E2E des rôles, de l'accès LAN HTTPS, du modèle réel, de
l'envoi réel autorisé, de la charge, de la restauration et de la reprise
après redémarrage. Docker ne redémarre pas un conteneur uniquement parce
qu'il est unhealthy : surveiller les health checks et les journaux.
Configurer le service Docker au démarrage système ; les services permanents
ont restart: unless-stopped. Vérifier un redémarrage complet du serveur.
