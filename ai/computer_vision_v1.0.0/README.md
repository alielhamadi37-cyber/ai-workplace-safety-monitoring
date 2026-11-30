# Emplacement d'intégration du package validé `computer_vision_v1.0.0`

Déposez ici le contenu extrait du package validé de la Personne 1 (`computer_vision_v1.0.0/`), en conservant sa structure interne inchangée :

```text
ai/computer_vision_v1.0.0/
├── computer_vision/
├── configs/
├── models/
│   └── ppe_yolo11n_exp04_v1.0.0.pt
├── contracts/
├── fixtures/
├── reports/
├── tests/
├── source_snapshot/
├── demo.py
├── README.md
├── INSTALLATION.md
├── INTEGRATION.md
├── requirements.txt
├── requirements-dev.txt
└── package_manifest.csv
```

> **Note d'isolation** : Le backend exécute l'inférence dans un worker isolé en sous-processus avec `PYTHONPATH` pointant uniquement vers `AI_PACKAGE_DIR` (et optionnellement un interpréteur Python dédié via `AI_PYTHON_EXECUTABLE`). Cela évite toute collision d'import avec l'ancien dossier `computer_vision/` situé à la racine du dépôt.
>
> Les fichiers de poids (`.pt`), datasets et rapports générés ne doivent pas être commités dans le dépôt public.
