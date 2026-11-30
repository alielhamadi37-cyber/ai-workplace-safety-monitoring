# SiteGuard AI frontend

React + Vite dashboard for the AI-Based Workplace Safety Monitoring System.

## Run locally

```powershell
npm install
npm run dev
```

By default, the Vite development server proxies `/api/*` to `http://127.0.0.1:8000`. Set `VITE_API_PROXY_TARGET` if FastAPI runs elsewhere. To call a backend directly (for example in a deployed build), set `VITE_API_BASE_URL` to its origin; the backend must allow the frontend origin through CORS.

The API base URL can be configured in a local `.env` file. See `.env.example`.

## Available routes

- `/dashboard`
- `/monitoring`
- `/incidents`
- `/analytics`
- `/cameras`
- `/assistant`
- `/settings`

## Integration status

The frontend uses the existing FastAPI `/health`, `/incidents/`, `/incidents/stats`, and `/incidents/{incident_id}` endpoints. The incident list is limited to 100 records per request because that is the API's current maximum. Dashboard and analytics show explicitly labeled sample records when the API cannot be reached; incident management never substitutes sample records.

Live streams, computer-vision detections, camera CRUD endpoints, alert delivery, and the LLM summarization service are not currently exposed by the backend. Monitoring demo mode plays the local prerecorded `test_videos/chantier.mp4` clip with clearly labeled illustrative detection overlays; it is not a live stream or YOLO output. Camera inventory and notification/display preferences are stored only in the current browser.

## Checks

```powershell
npm run lint
npm run build
```
