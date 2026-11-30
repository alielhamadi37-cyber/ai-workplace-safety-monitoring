# Legacy Computer Vision Prototype

Ce package `computer_vision/` à la racine correspond au prototype initial du dépôt (lecture vidéo, détection simple, suivi basique et règles naïves).

Il est **conservé temporairement pour compatibilité**, mais :
- Il ne doit **pas** être utilisé à la place du package validé `computer_vision_v1.0.0` (EXP04) installé dans `ai/computer_vision_v1.0.0/`.
- Sa logique de détection de violation dans `violations/violation_detector.py` ne gère pas l'état `UNKNOWN` et ne doit pas être exécutée en aval du pipeline validé.
- L'adaptateur d'inférence du backend (`backend/app/services/inference_service.py`) lance un worker isolé configuré sur `AI_PACKAGE_DIR` afin d'éviter toute collision sur le nom de module `computer_vision`.
