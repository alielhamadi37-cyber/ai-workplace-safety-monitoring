# Automatisation n8n : alertes SiteGuard AI

Ce dossier contient le workflow n8n qui prévient les superviseurs (Telegram + Gmail)
dès que l'IA signale un **incident suspect** (casque ou gilet absent).

n8n ne fait que **lire** l'API. Il ne confirme ni ne modifie jamais un incident :
c'est un humain qui vérifie dans le tableau de bord (page Incidents).

## Fonctionnement

```
⏰ Toutes les minutes
  → 🌐 Lire les incidents (API)      GET /suspected-incidents?review_status=PENDING_REVIEW
  → 🧹 Nouveaux seulement            1 incident = 1 seule alerte (mémoire des incident_id)
  → 🎨 Préparer l'alerte             gravité 🔴🟠🟡, textes en français, jauge de certitude
  → 📱 Telegram superviseurs   ┐     envoyés en parallèle :
  → 📧 Gmail superviseur       ┘     si l'un échoue, l'autre part quand même
```

Niveau de gravité selon `peak_negative_ratio` (certitude de l'IA) :

| Certitude | Gravité |
|---|---|
| ≥ 85 % | 🔴 CRITIQUE |
| ≥ 70 % | 🟠 ÉLEVÉ |
| < 70 % | 🟡 À VÉRIFIER |

## Installation

1. Lancer n8n avec Docker :
   ```bash
   docker volume create n8n_data
   docker run -d --name n8n --restart unless-stopped -p 5678:5678 \
     -e GENERIC_TIMEZONE=Africa/Casablanca -e TZ=Africa/Casablanca \
     -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n
   ```
2. Ouvrir http://localhost:5678, menu **⋯ → Import from File**, choisir `siteguard-alertes.json`.
3. Remplacer les deux valeurs à compléter :
   - `📱 Telegram superviseurs` → **Chat ID** : `REMPLACER_PAR_CHAT_ID_DU_GROUPE`
   - `📧 Gmail superviseur` → **To** : `REMPLACER_PAR_EMAIL_SUPERVISEUR`
4. Créer les identifiants dans n8n (jamais dans Git) :
   - **Telegram API** : le token du bot donné par @BotFather.
   - **Gmail OAuth2** : Client ID et Client Secret d'un client OAuth Google Cloud
     (API Gmail activée, URI de redirection `http://localhost:5678/rest/oauth2-credential/callback`).
5. Cliquer sur **Publish**.

## Adresse de l'API

n8n tourne dans Docker : il joint l'API du PC via `http://host.docker.internal:8000`.
Si l'API tourne dans le même `docker compose`, remplacer par `http://backend:8000`.

Pour les tests, l'URL contient `include_synthetic=true` (incidents de démo et mock).
Avec le vrai modèle en production, passer à `include_synthetic=false`.

## Tester sans vraie vidéo

Tableau de bord → **Monitoring** → **Explicit Mock Adapter (test only)** → vidéo `chantier.mp4`
→ **Start processing job**. En moins d'une minute, l'alerte arrive sur Telegram et par email.

## Sécurité

- Aucun token, mot de passe ni adresse email n'est stocké dans ce dépôt.
- Les identifiants restent uniquement dans n8n (volume Docker `n8n_data`).
- L'alerte indique toujours « incident SUSPECT, revue humaine requise ».
