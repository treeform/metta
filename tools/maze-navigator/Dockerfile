FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY tools/maze-navigator/ .

RUN uv sync --no-dev

VOLUME /app/state

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
