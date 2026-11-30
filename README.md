# AI Workplace Safety Monitoring (SiteGuard AI)

Plateforme modulaire de surveillance de la sécurité au travail (détection EPI : casque et gilet haute visibilité) basée sur **FastAPI**, **PostgreSQL**, **React + Vite**, et préparée pour l'intégration du package validé de vision par ordinateur **`computer_vision_v1.0.0` (modèle EXP04 / YOLO11n)**.

> **Statut scientifique et sécurité** : Le modèle EXP04 (`v1.0.0`) est un prototype supervisé par l'humain (`production_approved = false`, `human_review_required = true`, `automatic_alerts = false`, `automatic_confirmation = false`). L'application fonctionne pleinement même lorsque le package IA n'est pas encore installé, en signalant explicitement l'indisponibilité de l'inférence réelle.

---

## Architecture générale

```text
[Interface React + Vite (frontend/)]
   ├── Mode Démonstration (chantier.mp4 + données statiques identifiées)
   ├── Mode Vidéo Traitée (upload -> /processing/jobs -> résultats & revue)
   └── Revue Humaine des Incidents (/suspected-incidents -> /review)
            │
            ▼  HTTP / JSON & Multipart (/api)
[API FastAPI (backend/)]
   ├── Routes: /health, /incidents/*, /model/*, /processing/*, /events/*, /suspected-incidents/*
   ├── Migrations contrôlées: Alembic (backend/alembic/)
   └── Adaptateur d'inférence (backend/app/services/inference_service.py)
            │
            ├──► Worker isolé en sous-processus (backend/app/workers/inference_worker.py)
            │      └── PYTHONPATH isolé -> ai/computer_vision_v1.0.0/ (PPEPipeline EXP04)
            └──► MockInferenceAdapter (opt-in explicite uniquement pour tests)
            │
            ▼  SQLAlchemy ORM
[PostgreSQL 16 (docker-compose.yml)]
   ├── incidents (compatibilité API existante)
   ├── processing_sessions
   ├── suspected_incidents
   ├── incident_lifecycle_events (idempotence par event_id)
   └── frame_observations (états COMPLIANT / UNKNOWN / SUSPECTED_VIOLATION)
```

---

## Rôle de chaque partie du dépôt

### `backend/` — API REST, persistance et orchestration d'inférence
- `backend/app/config.py` : Configuration typée (`pydantic-settings`) chargée depuis `.env`, incluant la politique de sécurité obligatoire (`safety_policy`).
- `backend/app/database.py` : Moteur SQLAlchemy et session `get_db()`.
- `backend/app/models/` :
  - `incident.py` : Table historique `incidents` préservée pour rétrocompatibilité (`confidence` désormais nullable si indisponible).
  - `ai_monitoring.py` : Nouvelles entités `ProcessingSession`, `SuspectedIncident`, `IncidentLifecycleEvent` et `FrameObservation`.
- `backend/app/schemas/` : Validation Pydantic (`incident.py`, `ai_monitoring.py`) avec mapping explicite `no-helmet -> NO_HELMET` et `no-vest -> NO_VEST`, interdiction d'auto-confirmation ou d'alertes automatiques.
- `backend/app/services/` :
  - `inference_service.py` : Vérification d'état du package/checkpoint (`/model/info`, `/model/health`), worker persistant isolé (`PersistentWorkerInferenceAdapter`) et adaptateur de test (`MockInferenceAdapter`).
  - `video_validation.py` : Validation d'extension, taille maximale, lisibilité/durée OpenCV et confinement strict des chemins d'artefacts.
  - `processing_service.py` : Cycle de vie des jobs (`PENDING` → `RUNNING` → `COMPLETED`/`FAILED`), stockage des observations par frame et ingestion des événements générés.
  - `event_ingestion_service.py` : Ingestion idempotente (`INCIDENT_OPENED`, `INCIDENT_CLOSED`), isolation de session, routage des événements synthétiques et décision de revue humaine.
  - `incident_service.py` : Service historique des incidents.
- `backend/app/workers/inference_worker.py` : Sous-processus persistant chargeant `PPEPipeline` une seule fois avec `PYTHONPATH` restreint à `AI_PACKAGE_DIR`.
- `backend/app/routes/` : Routeurs `incidents.py`, `model.py`, `processing.py`, `events.py`.
- `backend/alembic/` : Migrations contrôlées de schéma (`0001_baseline_and_ai_integration.py`).
- `backend/tests/test_ai_integration.py` : Suite de tests d'intégration couvrant démarrage sans modèle, validation vidéo, cycle des jobs, ingestion, idempotence, isolation et politique de sécurité.

### `frontend/` — Interface web SiteGuard AI (React 19 + Vite 8)
- `src/services/` :
  - `api.js` : Client HTTP gérant correctement les uploads `FormData` sans forcer `application/json`.
  - `modelService.js`, `processingService.js`, `monitoringService.js`, `incidentService.js`, `dashboardService.js`, `cameraService.js`.
- `src/pages/` & `src/components/` :
  - `LiveMonitoring.jsx` & `VideoProcessingPanel.jsx` : Bascule explicite entre **Demonstration mode**, **Processed-video mode** (upload vidéo, suivi du job, lecture vidéo annotée, statistiques sans confondre `UNKNOWN` et `COMPLIANT`) et **Live camera mode** (non activé tant que le streaming continu n'est pas implémenté).
  - `IncidentsPage.jsx` & `IncidentDetails.jsx` : Onglet **AI Suspected Incidents** avec workflow de revue humaine (`CONFIRMED_VIOLATION`, `DISMISSED`, `INCONCLUSIVE`) et onglet **Legacy Records** préservé.
  - `DashboardPage.jsx`, `SettingsPage.jsx`, `Sidebar.jsx` : Affichage réel de l'état de préparation du modèle (`/model/health`, `/model/info`) et des restrictions du prototype.
  - `AnalyticsPage.jsx`, `CamerasPage.jsx`, `AssistantPage.jsx` : Analytique, inventaire local des caméras et interface réservée au futur assistant LLM.

### `ai/` et `computer_vision/` — Séparation propre entre legacy et package validé
- `ai/computer_vision_v1.0.0/` : Emplacement cible d'extraction du package validé de la Personne 1 (voir [AI_INTEGRATION.md](./AI_INTEGRATION.md)).
- `ai/datasets/`, `ai/models/`, `ai/training/` : Ressources ML (datasets et poids exclus de Git).
- `computer_vision/` : Ancien prototype conservé temporairement à la racine ; `violations/violation_detector.py` a été corrigé pour classer les détections manquantes en `UNKNOWN` plutôt qu'en fausse violation, et n'est jamais importé par le worker isolé.

### Infrastructure & dossiers complémentaires
- `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` : Déploiement PostgreSQL 16 (par défaut) et stack complète (`--profile app`).
- `requirements-backend.txt`, `requirements-ai.txt`, `requirements-dev.txt`, `requirements.txt` : Séparation des dépendances backend et IA (évitant les conflits PyTorch/NumPy et maintenant une seule distribution OpenCV par environnement).
- `test_videos/chantier.mp4`, `incidents/`, `automation/`, `docs/` : Vidéo de démonstration, stockage local des captures et dossiers de support.

---

## Configuration & Variables d'environnement

Copiez `.env.example` vers `.env` et adaptez selon votre environnement (ne commitez jamais `.env`) :

```powershell
Copy-Item .env.example .env
```

Principales variables (voir [.env.example](./.env.example)) :
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`
- `AI_PACKAGE_DIR=./ai/computer_vision_v1.0.0`
- `AI_MODEL_PATH=./ai/computer_vision_v1.0.0/models/ppe_yolo11n_exp04_v1.0.0.pt`
- `AI_PYTHON_EXECUTABLE` (optionnel : chemin vers le Python du venv IA dédié)
- `AI_DEVICE=auto`, `AI_PROCESSING_FPS=5`
- `AI_INFERENCE_ENABLED=false` (`true` une fois EXP04 installé)
- `AI_ALLOW_MOCK_INFERENCE=false` (`true` uniquement pour tester avec l'adaptateur mock explicite)
- `AI_OUTPUT_DIR=./runtime/runs`, `AI_UPLOAD_DIR=./runtime/uploads`

---

## Démarrage local

### 1. Base de données PostgreSQL & Migrations Alembic

```powershell
docker compose up -d
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-backend.txt
pip check
python -m alembic -c backend/alembic.ini upgrade head
```

### 2. Backend FastAPI

```powershell
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Documentation interactive Swagger : `http://127.0.0.1:8000/docs`.

### 3. Frontend React + Vite

```powershell
cd frontend
npm install
npm run dev
```

Application accessible sur `http://127.0.0.1:5173` (proxy `/api/*` vers `http://127.0.0.1:8000`).

### 4. Stack Docker complète (optionnel)

```powershell
docker compose --profile app up -d --build
```
Frontend Nginx sur `http://localhost:8080`, Backend sur `http://localhost:8000`, PostgreSQL sur `localhost:5432`.

---

## Installation du package IA EXP04 (Personne 1)

Les spécifications exactes, contrats d'événements et instructions pas-à-pas pour la Personne 1 sont détaillés dans [AI_INTEGRATION.md](./AI_INTEGRATION.md).

Résumé rapide :
1. Extraire `computer_vision_v1.0.0` dans `ai/computer_vision_v1.0.0/`.
2. Créer un environnement Python dédié (référence : Python 3.13.16) avec PyTorch (CPU ou CUDA 13.0) + `pip install -r requirements-ai.txt` + `pip check`.
3. Relancer les 49 tests pytest d'origine dans `ai/computer_vision_v1.0.0/tests`.
4. Renseigner `AI_PYTHON_EXECUTABLE`, `AI_INFERENCE_ENABLED=true` et redémarrer le backend.

---

## Exécution des tests

### Tests backend
```powershell
python -m unittest discover -s backend/tests -v
# Ou avec pytest (après pip install -r requirements-dev.txt) :
pytest backend/tests -v
```

### Tests, lint et build frontend
```powershell
node --test frontend/tests/apiAndAdapters.test.mjs
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## Limitations connues

- **Pas de streaming CCTV continu** : le package EXP04 traite des fichiers vidéo complets ; le mode *Live camera* reste explicitement désactivé tant qu'un pipeline RTSP temps réel n'est pas ajouté.
- **Inventaire caméras & préférences locales** : la page *Cameras* et les préférences d'affichage sont persistées dans le `localStorage` du navigateur (pas de CRUD caméras côté backend).
- **Assistant IA** : interface prête dans `AssistantPage.jsx`, en attente de la connexion d'un service LLM.
- **Prototype supervisé** : les seuils EXP04 ne valident pas encore les critères d'acceptation en production autonome ; toute confirmation d'infraction nécessite une revue humaine explicite.
