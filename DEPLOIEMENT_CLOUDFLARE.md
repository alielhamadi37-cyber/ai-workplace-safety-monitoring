# Déployer SiteGuard AI sur Internet avec un tunnel Cloudflare

Toute l'application (PostgreSQL, API + worker EXP04, interface React, n8n) tourne
dans Docker sur **un seul ordinateur** (le Mac de l'équipe). Un conteneur
`cloudflared` ouvre un tunnel sortant vers Cloudflare et donne une adresse
publique en **HTTPS**. Aucun port à ouvrir sur la box, aucune IP publique, gratuit.

```text
Navigateur / Telegram ──HTTPS──► Cloudflare ──tunnel──► cloudflared ──► frontend (nginx :80)
                                                                          ├── /      → interface React
                                                                          └── /api/  → backend :8000 ──► postgres
                                                                                         │  worker EXP04 (CPU)
                                                                                         └──◄ n8n :5678 (lit l'API chaque minute) ──► Telegram
```

Seule l'interface (et l'API via `/api`) est publique. PostgreSQL, l'API directe
(:8000) et l'éditeur n8n (:5678) restent accessibles **uniquement depuis le Mac**.

Fichiers ajoutés pour ça :

| Fichier | Rôle |
|---|---|
| `docker-compose.deploy.yml` | Surcouche de `docker-compose.yml` : IA activée, n8n, tunnel, ports limités au Mac |
| `deploy/nginx/default.conf` | nginx public : même routage que `frontend/nginx.conf` + mot de passe optionnel |
| `deploy/nginx/auth/` | Dossier (ignoré par Git) où mettre le mot de passe |
| `backend/Dockerfile` | Option `INSTALL_AI=true` : installe PyTorch CPU + Ultralytics dans l'image |

---

## 1. Prérequis (une seule fois)

1. **Docker Desktop** pour Mac installé et lancé.
   Réglages → Resources : au moins **6 Go de RAM** et 4 CPU.
2. Le repo à jour sur la branche mère `feature/backend-setup` (après la fusion de
   `feature/integration`) : `git checkout feature/backend-setup && git pull`.
3. **Les poids du modèle** (zip privé de Taha) décompressés à leur place, comme pour
   le lancement local. Ce fichier doit exister :
   ```bash
   ls ai/computer_vision_v1.0.0/models/ppe_yolo11n_exp04_v1.0.0.pt
   ```
   Il n'est jamais copié dans l'image ni dans Git : il est monté en lecture seule.
4. Arrêter ce qui occupe déjà les ports 5432, 8000, 8080 ou 5678 sur le Mac :
   le backend lancé à la main (`Ctrl+C` dans son terminal), le front Vite,
   un ancien conteneur n8n (`docker stop n8n`), un PostgreSQL local éventuel.

> Ton zsh recharge `.env` dans le shell à chaque `cd`. Docker Compose donne la
> priorité aux variables du shell sur le fichier `.env`. Après chaque
> modification de `.env`, **ouvre un nouveau terminal** avant de relancer.

## 2. Compléter `.env`

À la racine du repo, ajoute (ou complète) ces lignes dans `.env` :

```dotenv
# Connexion au tableau de bord : le site est public, change le mot de passe !
ADMIN_USERNAME=admin
ADMIN_PASSWORD=un-vrai-mot-de-passe
# Une longue chaîne au hasard (sinon tout le monde est déconnecté à chaque redémarrage)
AUTH_SECRET_KEY=colle-ici-le-resultat-de-openssl-rand-hex-32
```

Pour générer `AUTH_SECRET_KEY` : `openssl rand -hex 32`.
Sans `ADMIN_PASSWORD` dans `.env`, le lancement s'arrête avec un message clair.

Pas besoin de toucher aux variables `AI_*` : le fichier de déploiement force les
bons chemins dans le conteneur (`/app/ai/...`, `python`, `cpu`).

## 3. Tout lancer

```bash
cd ~/Desktop/ai-workplace-safety-monitoring
docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app up -d --build
```

Le **premier build prend 10 à 20 minutes** (PyTorch CPU ≈ 1 Go). Les suivants
sont rapides. Vérifier que tout tourne :

```bash
docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app ps
```

Les 5 services `postgres`, `backend`, `frontend`, `n8n`, `tunnel` doivent être `running`.

Astuce : crée un alias pour ne pas retaper la commande.

```bash
echo "alias sg='docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app'" >> ~/.zshrc
# ensuite : sg ps, sg logs -f backend, sg up -d, sg down
```

## 4. Récupérer l'adresse publique

```bash
docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app logs tunnel | grep trycloudflare
```

Tu obtiens une adresse du type `https://mots-aleatoires-1234.trycloudflare.com`.
C'est l'adresse à donner au jury / à l'équipe, avec l'identifiant et le mot de
passe de `.env`.

## 5. Configurer n8n (local uniquement)

1. Ouvre http://localhost:5678 sur le Mac. Si tu avais déjà créé ton compte et
   le workflow avec `docker run ... -v n8n_data:...`, ils sont repris (même volume).
   Sinon : crée le compte et importe `automation/n8n/siteguard-alertes.json`
   (voir `automation/n8n/README.md`).
2. Dans le nœud **🌐 Lire les incidents (API)**, remplace
   `http://host.docker.internal:8000` par **`http://backend:8000`**
   (n8n et le backend sont maintenant dans le même `docker compose`).
3. **Publish** le workflow. Toutes les minutes, il lit les incidents en attente
   et envoie l'alerte Telegram / Gmail.

n8n n'a pas besoin d'être public : c'est lui qui va chercher les incidents.

## 6. Vérifier depuis un autre appareil

Sur ton téléphone en 4G (pas le Wi-Fi du Mac) :

1. Ouvre l'adresse `https://….trycloudflare.com` : l'interface SiteGuard s'affiche.
2. `https://….trycloudflare.com/api/health` répond en JSON.
3. `https://….trycloudflare.com/api/model/health` : `degraded` est normal tant
   qu'aucun job n'a démarré le worker ; il passe à `ready` après le premier traitement.
4. Envoie une vidéo **de moins de 95 Mo** et suis le traitement.

## 7. Mot de passe en plus (optionnel)

L'interface a sa propre connexion (étape 2). Attention : l'API derrière `/api/`
reste lisible sans connexion par quelqu'un qui connaît l'adresse. Pour une
soutenance c'est acceptable (l'adresse `trycloudflare.com` est longue et
aléatoire). Pour tout bloquer, on peut ajouter un mot de passe commun devant
tout le site (le navigateur le demande une fois) :

```bash
# remplace jury et MotDePasse
docker run --rm httpd:2.4-alpine htpasswd -nbB jury 'MotDePasse' > deploy/nginx/auth/htpasswd
printf 'auth_basic "SiteGuard AI";\nauth_basic_user_file /etc/nginx/auth/htpasswd;\n' > deploy/nginx/auth/basic.conf
docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app restart frontend
```

Pour l'enlever : supprime `deploy/nginx/auth/basic.conf` et redémarre `frontend`.
Ces fichiers sont ignorés par Git.

## 8. Option : adresse fixe avec votre propre domaine

L'adresse `trycloudflare.com` change à chaque redémarrage du conteneur `tunnel`.
Pour une adresse fixe (ex. `siteguard.mondomaine.com`), il faut un domaine géré
par Cloudflare (compte gratuit, le domaine lui-même s'achète ~10 €/an).

1. Cloudflare Dashboard → **Zero Trust** → Networks → **Tunnels** → Create a tunnel
   → type **Cloudflared** → nom `siteguard`.
2. À l'étape d'installation, copie seulement le **token** (la longue chaîne après `--token`).
3. Onglet **Public Hostname** : sous-domaine `siteguard`, domaine `mondomaine.com`,
   service **HTTP** → `frontend:80`.
4. Dans `.env` :
   ```dotenv
   CLOUDFLARED_COMMAND=tunnel --no-autoupdate run
   CLOUDFLARE_TUNNEL_TOKEN=eyJ...le-token...
   ```
5. Nouveau terminal, puis :
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app up -d tunnel
   ```

Avec un domaine, on peut remplacer le mot de passe nginx par **Cloudflare Access**
(Zero Trust → Access → Applications → Self-hosted) : connexion par code reçu par
e-mail, limitée aux adresses de l'équipe et du jury. Gratuit jusqu'à 50 utilisateurs.

## 9. Au quotidien

| Action | Commande (`sg` = alias de l'étape 3) |
|---|---|
| Voir l'état | `sg ps` |
| Logs du backend / worker | `sg logs -f backend` |
| Redémarrer après un `git pull` | `sg up -d --build backend frontend` (le tunnel garde son adresse) |
| Tout arrêter | `sg down` (les données restent dans les volumes) |
| Empêcher le Mac de dormir pendant la démo | `caffeinate -dims` dans un terminal ouvert |

## 10. Limites à connaître

- **Le Mac doit rester allumé, éveillé et connecté** : c'est lui le serveur.
- **Taille d'upload : 100 Mo maximum** côté Cloudflare (offre gratuite). L'API est
  réglée à 95 Mo (`AI_MAX_UPLOAD_MB`) pour donner une erreur claire. Compresser
  les vidéos de téléphone si besoin (720p suffit) :
  `ffmpeg -i entree.mov -vf scale=-2:720 -c:v libx264 -crf 28 -an sortie.mp4`
- **Vitesse** : le worker tourne sur CPU (~2 images/s, à 5 FPS analysées).
  Une vidéo de 1 min prend ~3 min. Docker sur Mac peut être un peu plus lent
  que l'installation native.
- Le **quick tunnel** (`trycloudflare.com`) est fait pour les tests et démos :
  pas de garantie de disponibilité, 200 requêtes simultanées max. Parfait pour
  une soutenance, pas pour de la production.
- Les données restent dans les volumes Docker `postgres_data`, `runtime_data`,
  `n8n_data`. `sg down -v` les **efface** : ne pas utiliser sans raison.

## 11. Dépannage

| Symptôme | Cause probable / solution |
|---|---|
| `port is already allocated` | Un service local tourne encore (étape 1.4). `lsof -i :8000` pour le trouver. |
| `/api/model/health` reste `unavailable` | Le fichier `.pt` n'est pas à `ai/computer_vision_v1.0.0/models/`. Vérifier puis `sg restart backend`. |
| Job en échec, `Killed` dans `sg logs backend` | Pas assez de RAM pour Docker : monter à 6–8 Go dans Docker Desktop. |
| Erreur 413 à l'upload | Vidéo > 95 Mo : la compresser (voir limites). |
| Pas de message Telegram | Workflow n8n pas publié, ou l'URL du nœud API est encore `host.docker.internal` : la remplacer par `http://backend:8000` (étape 5). |
| `ADMIN_PASSWORD` manquant au lancement | Ajouter `ADMIN_PASSWORD=...` dans `.env`, ouvrir un nouveau terminal, relancer. |
| L'adresse publique ne répond plus | Le conteneur `tunnel` a redémarré : nouvelle adresse dans `sg logs tunnel`. |
| Le build échoue sur `torch` | Vérifier la connexion Internet du Mac et relancer `sg build backend`. En dernier recours, voir le plan B ci-dessous. |

### Plan B : sans Docker pour le backend

Si l'image IA ne se construit pas, on garde l'installation native qui marche déjà
sur le Mac (backend + `.venv-ai`) et on expose juste le front Vite :

```bash
brew install cloudflared
# terminal 1 : backend comme d'habitude (port 8000)
# terminal 2 : front, en autorisant les adresses trycloudflare
cd frontend && __VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS=.trycloudflare.com npm run dev
# terminal 3 : le tunnel vers le front Vite (qui relaie /api vers le backend)
cloudflared tunnel --url http://localhost:5173
```
