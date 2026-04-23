FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

# Copy workspace root files needed for dependency resolution
COPY pyproject.toml uv.lock ./
COPY tools/maze-navigator/pyproject.toml tools/maze-navigator/pyproject.toml

# Install only maze-navigator's dependencies
RUN uv sync --frozen --no-dev --package maze-navigator

# Copy the app source
COPY tools/maze-navigator/ tools/maze-navigator/

WORKDIR /app/tools/maze-navigator

VOLUME /app/tools/maze-navigator/data

EXPOSE 8000

CMD ["uv", "run", "--package", "maze-navigator", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
