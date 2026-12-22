FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-backend.txt requirements-ai.txt ./
RUN pip install --no-cache-dir -r requirements-backend.txt && pip check

# Optional: install the EXP04 inference stack (CPU PyTorch + Ultralytics) so the
# worker can run real inference inside the container. Off by default to keep the
# image small; docker-compose.deploy.yml turns it on with INSTALL_AI=true.
ARG INSTALL_AI=false
RUN if [ "$INSTALL_AI" = "true" ]; then \
        pip install --no-cache-dir torch==2.14.1 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cpu \
        && pip install --no-cache-dir -r requirements-ai.txt \
        && pip check; \
    fi

COPY backend ./backend
COPY computer_vision ./computer_vision
COPY ai ./ai

ENV PYTHONPATH=/app/backend

EXPOSE 8000

CMD ["sh", "-c", "python -m alembic -c backend/alembic.ini upgrade head && uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"]
