# Image of Bibliograph, see docs/administration/deployment.md. Needs the submodules:
#   git submodule update --init && podman build -t localhost/bibliograph .
ARG PYTHON_VERSION=3.13
ARG NODE_VERSION=26

# The client is the same for all processors, so it is compiled only once
FROM --platform=$BUILDPLATFORM docker.io/library/node:${NODE_VERSION}-slim AS client
WORKDIR /src/client
# The compiler takes minutes, and changes only with the submodule
COPY client/qooxdoo qooxdoo
COPY client/package.json client/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund && npm_config_ignore_scripts=true npm run build:qooxdoo
COPY client ./
COPY themes ../themes
COPY plugins ../plugins
RUN npm run build && find compiled/build -name '*.map' -delete

# Not "slim", because uv needs Git for some packages
FROM docker.io/library/python:${PYTHON_VERSION} AS server
RUN pip install --no-cache-dir uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
COPY libraries libraries
RUN uv sync --locked --no-dev --no-editable
COPY server/bibliograph server/bibliograph
COPY plugins plugins
# The manual, and the number of the version
COPY docs docs
COPY package.json ./
# The clients of the plugins are part of the compiled client
RUN rm -rf plugins/*/client plugins/*/tests

FROM docker.io/library/python:${PYTHON_VERSION}-slim
LABEL org.opencontainers.image.source=https://github.com/cboulanger/bibliograph \
      org.opencontainers.image.licenses=MIT
# Programs of the plugin for text recognition. Languages by the names of the Debian packages (tesseract-ocr-<language>)
ARG TESSERACT_LANGS="eng deu fra ita spa por nld lat grc ell rus pol ces"
RUN apt-get update \
    && apt-get install -y --no-install-recommends ghostscript tesseract-ocr $(printf 'tesseract-ocr-%s ' $TESSERACT_LANGS) \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 1000 --create-home bibliograph && install -d -o bibliograph -g bibliograph /data /keys
WORKDIR /app
COPY --from=server /app ./
COPY --from=client /src/client/compiled/build client/compiled/build
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/server PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    BIBLIOGRAPH_DATA_DIR=/data BIBLIOGRAPH_SECRETS_KEY_FILE=/keys/secrets.key
# What the image was built from. Last, because it changes with each build
ARG COMMIT="" COMMIT_DATE=""
ENV BIBLIOGRAPH_COMMIT=$COMMIT BIBLIOGRAPH_COMMIT_DATE=$COMMIT_DATE
USER bibliograph
VOLUME ["/data", "/keys"]
EXPOSE 8000
# Open event streams would delay the end, so do not wait long for them
CMD ["uvicorn", "bibliograph.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "3"]
