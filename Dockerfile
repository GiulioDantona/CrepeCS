# Vaccine Navigator: FastAPI backend + static frontend in one container.
# ONE worker on purpose: phone upload sessions live in this process's memory (15 min max).
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Dependencies first (cached layer), then the code and data the app reads at run time.
COPY backend ./backend
RUN pip install --no-cache-dir ./backend
COPY knowledge ./knowledge
COPY frontend ./frontend
COPY pdf-design/render.py ./pdf-design/render.py
COPY pdf-design/templates ./pdf-design/templates
COPY pdf-design/fonts ./pdf-design/fonts
COPY Data/Vaccination_booklets ./Data/Vaccination_booklets

# --app-dir backend runs the source tree (paths to knowledge/, frontend/, pdf-design/ are
# relative to it). ANTHROPIC_API_KEY comes from the environment (Worker secret on Cloudflare).
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "navigator.api:app", "--app-dir", "backend", \
     "--host", "0.0.0.0", "--port", "8080", "--workers", "1", \
     "--proxy-headers", "--forwarded-allow-ips=*", "--no-access-log"]
