<div align="center">

<img src="docs/assets/banner.svg" alt="SiteGuard AI : surveillance de la sécurité au travail par vision par ordinateur" width="100%">

<br><br>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![YOLO11n](https://img.shields.io/badge/YOLO11n-111F68?style=for-the-badge&logo=ultralytics&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![n8n](https://img.shields.io/badge/n8n-EA4B71?style=for-the-badge&logo=n8n&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

**[Démo](#demo)** · **[Fonctionnement](#fonctionnement)** · **[Technologies](#technologies)** · **[Visite guidée](#visite)** · **[Équipe](#equipe)** · **[Installation](#installation)**

</div>

SiteGuard AI analyse des vidéos de chantier et repère les ouvriers **sans casque** ou **sans gilet haute visibilité**. Chaque cas détecté devient un « incident suspect », envoyé au superviseur par Telegram et par email. C'est toujours une personne qui confirme ou rejette l'incident dans le tableau de bord.

<a id="demo"></a>

## 🎬 Démo

<div align="center">
<img src="docs/assets/demo.gif" alt="Connexion, tableau de bord, analyse d'une vidéo, incidents et statistiques" width="850">
</div>

**Vidéo complète (13 min 33) :** le lien Google Drive sera ajouté ici. <!-- LIEN_VIDEO -->

| Partie | Présentée par | Contenu |
|---|---|---|
| ⚙️ Backend et API | Ali El Hamadi | Architecture FastAPI, trajet d'une requête, endpoints Swagger, connexion |
| 🧠 Modèle YOLO | Ali El Hamadi, pour Taha Mohamed Adib (malade le jour du tournage) | Les 8 notebooks, le choix d'EXP04, l'évaluation, l'intégration |
| 🔔 Automatisation | Saad Idrissi | Bot Telegram, workflow n8n, Gmail, alertes en direct |
| 🖥️ Interface et déploiement | Mohamed Bouhassoune | Tableau de bord, analyse d'une vidéo, revue d'un incident, Docker et Cloudflare |

<a id="fonctionnement"></a>

## 🔄 Fonctionnement

```mermaid
flowchart LR
    V["🎥 Vidéo<br>de chantier"] --> UI["🖥️ Interface<br>React"]
    UI -->|"POST /processing/jobs"| API["⚙️ API<br>FastAPI"]
    API --> W["🧠 Worker IA<br>YOLO11n + ByteTrack"]
    W -->|incident suspect| API
    API <--> DB[("🐘 PostgreSQL")]
    N["🔁 n8n"] -->|"lit l'API chaque minute"| API
    N --> T["📱 Telegram"]
    N --> G["📧 Gmail"]
    T --> H["👷 Superviseur"]
    G --> H
    H -->|confirme ou rejette| UI

    classDef ia fill:#ede9fe,stroke:#7c3aed,color:#2e1065
    classDef app fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef alerte fill:#ffe4e6,stroke:#e11d48,color:#4c0519
    classDef humain fill:#dcfce7,stroke:#16a34a,color:#052e16
    class W ia
    class UI,API,DB app
    class N,T,G alerte
    class V,H humain
```

Le modèle ne se contente pas d'une seule image. Il suit chaque ouvrier, lui associe son casque et son gilet, puis vérifie la situation sur une **fenêtre de 2 secondes** (5 images analysées par seconde). Un incident n'est ouvert que si l'équipement est absent sur au moins **70&nbsp;%** des observations exploitables.

<a id="technologies"></a>

## 🛠️ Technologies

<table>
<tr><td><b>🧠 IA et données</b></td><td>
<table><tr align="center">
<td width="92"><img src="https://cdn.simpleicons.org/ultralytics/0B23A9/8FA2FF" height="38" alt=""><br><sub>YOLO11n</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/pytorch/pytorch-original.svg" height="38" alt=""><br><sub>PyTorch</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/opencv/opencv-original.svg" height="38" alt=""><br><sub>OpenCV</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/numpy/numpy-original.svg" height="38" alt=""><br><sub>NumPy</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/jupyter/jupyter-original.svg" height="38" alt=""><br><sub>Jupyter</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/googlecolab" height="38" alt=""><br><sub>Colab</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/roboflow" height="38" alt=""><br><sub>Roboflow</sub></td>
</tr></table></td></tr>
<tr><td><b>⚙️ Backend</b></td><td>
<table><tr align="center">
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/python/python-original.svg" height="38" alt=""><br><sub>Python</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/fastapi/fastapi-original.svg" height="38" alt=""><br><sub>FastAPI</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/pydantic" height="38" alt=""><br><sub>Pydantic</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/sqlalchemy" height="38" alt=""><br><sub>SQLAlchemy</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/postgresql/postgresql-original.svg" height="38" alt=""><br><sub>PostgreSQL</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/pytest/pytest-original.svg" height="38" alt=""><br><sub>Pytest</sub></td>
</tr></table></td></tr>
<tr><td><b>🖥️ Frontend</b></td><td>
<table><tr align="center">
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/react/react-original.svg" height="38" alt=""><br><sub>React 19</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/reactrouter" height="38" alt=""><br><sub>React Router</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/vitejs/vitejs-original.svg" height="38" alt=""><br><sub>Vite 8</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/javascript/javascript-original.svg" height="38" alt=""><br><sub>JavaScript</sub></td>
</tr></table></td></tr>
<tr><td><b>🔔 Alertes</b></td><td>
<table><tr align="center">
<td width="92"><img src="https://cdn.simpleicons.org/n8n" height="38" alt=""><br><sub>n8n</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/telegram" height="38" alt=""><br><sub>Telegram Bot</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/gmail" height="38" alt=""><br><sub>Gmail API</sub></td>
</tr></table></td></tr>
<tr><td><b>🚀 Déploiement</b></td><td>
<table><tr align="center">
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/docker/docker-original.svg" height="38" alt=""><br><sub>Docker</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/nginx/nginx-original.svg" height="38" alt=""><br><sub>Nginx</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/cloudflare" height="38" alt=""><br><sub>Cloudflare</sub></td>
<td width="92"><img src="https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/git/git-original.svg" height="38" alt=""><br><sub>Git</sub></td>
<td width="92"><img src="https://cdn.simpleicons.org/github/181717/ffffff" height="38" alt=""><br><sub>GitHub</sub></td>
</tr></table></td></tr>
</table>

S'y ajoutent ByteTrack (suivi des personnes), Alembic (migrations de la base), Pandas et Matplotlib (analyse des données) et Oxlint (qualité du code frontend).

<a id="visite"></a>

## 🧭 Visite guidée

### 🧠 1. Le modèle d'IA et les notebooks

L'entraînement est documenté dans **[8 notebooks](https://github.com/alielhamadi37-cyber/ai-workplace-safety-monitoring/tree/feature/yolo-notebook-archive/notebooks)**, de l'analyse des données jusqu'au suivi en vidéo.

<table>
<tr>
<td width="50%"><img src="docs/assets/screens/nb_preparation.jpg" alt="Notebook 03"><br><sub><b>Notebook 03</b> : préparation des données</sub></td>
<td width="50%"><img src="docs/assets/screens/nb_evaluation.jpg" alt="Notebook 07"><br><sub><b>Notebook 07</b> : évaluation finale du modèle EXP04</sub></td>
</tr>
</table>

<details>
<summary><b>Voir le contenu des 8 notebooks</b></summary>

| Notebook | Rôle |
|---|---|
| `01_environment_setup` | Vérification du GPU et installation des outils |
| `02_dataset_analysis` | Analyse des jeux de données |
| `03_data_preparation` | Enrichissement, harmonisation des classes, suppression des doublons, augmentation |
| `04_model_training` | Premiers entraînements |
| `05_improved_training` | Entraînement amélioré |
| `06_model_optimization` | Comparaison des expériences et choix du modèle |
| `07_final_model_evaluation` | Évaluation sur un jeu de test indépendant |
| `08_video_inference_and_tracking` | Détection, suivi et vérification dans le temps |

</details>

Le modèle retenu, **EXP04** (YOLO11n, 960 px), reconnaît 5 classes : `helmet`, `no-helmet`, `vest`, `no-vest` et `person`. Résultats sur un jeu de test indépendant de 90 images et 623 annotations :

<div align="center">

| Précision | Rappel | mAP50 | mAP50-95 |
|:---:|:---:|:---:|:---:|
| **0,770** | **0,790** | **0,772** | **0,384** |

<img src="docs/assets/screens/detection.jpg" alt="Deux personnes suivies, une sans casque et une sans gilet" width="560">

<sub>Détection sur une de nos vidéos : une personne sans casque, une autre sans gilet.</sub>

</div>

> [!IMPORTANT]
> EXP04 est un prototype académique. Il n'atteint pas les critères que nous avions fixés pour un usage autonome, d'où la vérification humaine obligatoire de chaque incident.

### ⚙️ 2. L'API FastAPI

<table>
<tr>
<td width="50%"><img src="docs/assets/screens/swagger.jpg" alt="Documentation Swagger de l'API"><br><sub>Documentation interactive sur <code>/docs</code></sub></td>
<td width="50%"><img src="docs/assets/screens/backend_code.jpg" alt="Organisation du code backend"><br><sub>Code organisé en routes, services, modèles et schémas</sub></td>
</tr>
</table>

L'inférence tourne dans un **processus séparé**, qui charge le modèle une seule fois. L'API reste donc disponible pendant l'analyse d'une vidéo.

<details>
<summary><b>Voir les principaux endpoints</b></summary>

| Méthode | Endpoint | Rôle |
|---|---|---|
| `POST` | `/auth/login` | Connexion administrateur |
| `GET` | `/health`, `/model/health`, `/model/info` | État de l'API et du modèle |
| `POST` | `/processing/jobs` | Envoyer une vidéo à analyser |
| `GET` | `/processing/jobs/{job_id}` | Suivre une analyse |
| `GET` | `/processing/jobs/{job_id}/video` | Récupérer la vidéo annotée |
| `GET` | `/suspected-incidents` | Lister les incidents suspects |
| `POST` | `/suspected-incidents/{incident_id}/review` | Confirmer ou rejeter un incident |

</details>

### 🖥️ 3. L'interface React

<table>
<tr>
<td width="50%"><img src="docs/assets/screens/login.jpg" alt="Page de connexion"><br><sub><b>Connexion</b> administrateur</sub></td>
<td width="50%"><img src="docs/assets/screens/overview.jpg" alt="Tableau de bord"><br><sub><b>Overview</b> : dernière vidéo, incidents du jour, état du modèle</sub></td>
</tr>
<tr>
<td><img src="docs/assets/screens/monitoring.jpg" alt="Page Monitoring"><br><sub><b>Monitoring</b> : envoi d'une vidéo et résultat annoté</sub></td>
<td><img src="docs/assets/screens/incidents.jpg" alt="Page Incidents"><br><sub><b>Incidents</b> : liste filtrable à vérifier</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/assets/screens/incident_detail.jpg" alt="Détail d'un incident" width="72%"><br><sub><b>Revue</b> : image de preuve et extrait vidéo</sub></td>
<td><img src="docs/assets/screens/analytics.jpg" alt="Page Analytics"><br><sub><b>Analytics</b> : statistiques et export CSV</sub></td>
</tr>
</table>

### 🔔 4. Les alertes automatiques avec n8n

<div align="center">
<img src="docs/assets/screens/n8n_workflow.jpg" alt="Workflow n8n" width="850">
</div>

Chaque minute, n8n lit les incidents en attente, écarte ceux déjà signalés, prépare un message en français, puis l'envoie sur Telegram et Gmail. Il ne modifie jamais un incident.

<table>
<tr>
<td width="55%" align="center"><img src="docs/assets/screens/telegram.jpg" alt="Alerte Telegram"><br><sub>Alerte dans le groupe Telegram des superviseurs</sub></td>
<td width="45%" align="center"><img src="docs/assets/screens/gmail.jpg" alt="Alerte Gmail"><br><sub>Alerte reçue par email</sub></td>
</tr>
</table>

| Certitude de l'IA | Gravité |
|---|---|
| 85 % et plus | 🔴 Critique |
| 70 % à 85 % | 🟠 Élevé |
| Moins de 70 % | 🟡 À vérifier |

Le workflow et son guide sont dans [`automation/n8n`](automation/n8n/README.md).

### 🚀 5. Le déploiement avec Docker

<div align="center">
<img src="docs/assets/screens/docker.jpg" alt="Conteneurs dans Docker Desktop" width="850">
</div>

| Conteneur | Rôle |
|---|---|
| `safety_postgres` | Base de données PostgreSQL 16 |
| `safety_backend` | API FastAPI et worker IA |
| `safety_frontend` | Interface React servie par Nginx |
| `safety_n8n` | Alertes automatiques |
| `safety_tunnel` | Accès HTTPS public avec Cloudflare Tunnel |

<a id="equipe"></a>

## 👥 Équipe

<table>
<tr valign="top">
<td width="25%"><h4 align="center">⚙️<br>Ali El Hamadi</h4><p align="center"><b>Backend et API</b></p>Architecture du projet, API FastAPI, base PostgreSQL et migrations, worker d'inférence isolé, tests, première configuration Docker.</td>
<td width="25%"><h4 align="center">🧠<br>Taha Mohamed Adib</h4><p align="center"><b>Modèle d'IA</b></p>Préparation des données, expériences EXP01 à EXP05, évaluation finale, suivi des ouvriers en vidéo, intégration du modèle.</td>
<td width="25%"><h4 align="center">🔔<br>Saad Idrissi</h4><p align="center"><b>Automatisation</b></p>Bot Telegram, workflow n8n, envoi Gmail en OAuth2, niveaux de gravité, guide d'installation du workflow.</td>
<td width="25%"><h4 align="center">🖥️<br>Mohamed Bouhassoune</h4><p align="center"><b>Interface et déploiement</b></p>Nouvelle interface, connexion administrateur, intégration de toutes les parties, Docker Compose, mise en ligne avec Cloudflare.</td>
</tr>
</table>

<a id="installation"></a>

## 📦 Installation

**Prérequis :** Docker Desktop, avec au moins 6 Go de RAM.

**1. Récupérer le projet**

```bash
git clone https://github.com/alielhamadi37-cyber/ai-workplace-safety-monitoring.git
cd ai-workplace-safety-monitoring
cp .env.example .env
```

**2. Ajouter le modèle.** Les poids ne sont pas publiés sur GitHub : ils sont fournis avec l'archive du rendu. Il faut ces deux fichiers :

```text
ai/computer_vision_v1.0.0/models/ppe_yolo11n_exp04_v1.0.0.pt
ai/computer_vision_v1.0.0/reports/final_evaluation_summary.json
```

**3. Compléter `.env`**

```dotenv
AI_INFERENCE_ENABLED=true
ADMIN_USERNAME=admin
ADMIN_PASSWORD=choisir-un-vrai-mot-de-passe
```

**4. Lancer l'application.** Le premier build prend 10 à 20 minutes, à cause de PyTorch.

```bash
docker compose -f docker-compose.yml -f docker-compose.deploy.yml --profile app up -d --build postgres backend frontend n8n
```

| Service | Adresse |
|---|---|
| 🖥️ Interface | http://localhost:8080 |
| ⚙️ Documentation de l'API | http://localhost:8000/docs |
| 🔔 n8n | http://localhost:5678 |

**5. Tester.** Se connecter, ouvrir **Monitoring**, choisir `test_videos/chantier.mp4` et cliquer sur **Analyse video**.

Pour activer les alertes, importer le workflow en suivant [`automation/n8n/README.md`](automation/n8n/README.md) et utiliser l'adresse `http://backend:8000` dans le bloc « Lire les incidents (API) ». Pour une mise en ligne en HTTPS, voir [`DEPLOIEMENT_CLOUDFLARE.md`](DEPLOIEMENT_CLOUDFLARE.md).

<details>
<summary><b>Installation sans Docker, pour le développement</b></summary>

PostgreSQL reste lancé avec Docker. Sous Windows, remplacer `source .venv/bin/activate` par `.venv\Scripts\Activate.ps1`.

```bash
# Base de données et backend
docker compose up -d
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-backend.txt
python -m alembic -c backend/alembic.ini upgrade head
uvicorn app.main:app --app-dir backend --reload --port 8000
```

```bash
# Frontend, dans un deuxième terminal : http://localhost:5173
cd frontend
npm install
npm run dev
```

L'IA utilise son propre environnement Python (`requirements-ai.txt`), à indiquer dans `AI_PYTHON_EXECUTABLE`. Les étapes sont dans [`AI_INTEGRATION.md`](AI_INTEGRATION.md).

</details>

<details>
<summary><b>Lancer les tests</b></summary>

```bash
pip install -r requirements-dev.txt
pytest backend/tests -v
node --test frontend/tests/apiAndAdapters.test.mjs
npm --prefix frontend run lint
```

</details>

<details>
<summary><b>Structure du projet</b></summary>

```text
ai-workplace-safety-monitoring/
├── ai/computer_vision_v1.0.0/   Package IA : détection, suivi, vérification dans le temps
├── automation/n8n/              Workflow des alertes et son guide
├── backend/                     API FastAPI, worker, migrations Alembic, tests
├── computer_vision/             Ancien prototype, conservé pour référence
├── deploy/                      Configuration Nginx de production
├── docs/assets/                 Images de ce README
├── frontend/                    Interface React
├── test_videos/                 Vidéo de démonstration
├── docker-compose.yml           Base de données et application
└── docker-compose.deploy.yml    Déploiement complet : IA, n8n, tunnel
```

</details>

## ⚠️ Limites

- L'application analyse des vidéos enregistrées, pas un flux de caméra en direct.
- Sur processeur, l'analyse est plus lente que la vidéo : environ 2 images traitées par seconde.
- La connexion protège l'interface, mais pas encore tous les endpoints de l'API. Il faut donc restreindre l'accès à l'API avant un usage réel.

## 📚 Documentation

| Fichier | Contenu |
|---|---|
| [`AI_INTEGRATION.md`](AI_INTEGRATION.md) | Contrat technique entre le modèle et le backend |
| [`AI_HANDOVER.md`](AI_HANDOVER.md) | Validation et livraison du modèle |
| [`DEPLOIEMENT_CLOUDFLARE.md`](DEPLOIEMENT_CLOUDFLARE.md) | Mise en ligne en HTTPS |
| [`automation/n8n/README.md`](automation/n8n/README.md) | Installation des alertes |
