# spotify-playlist-backup as a container. Mount the data directory (config.yml, Spotify token,
# status.json) at /data. Stage "dev" is the devcontainer, the last stage "app" the image that runs
# the app (the default target).
FROM astral/uv:0.13.6-python3.14-trixie-slim AS base
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

# The environment with the app and its dependencies, without dev dependencies, in /app/.venv
FROM base AS build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# Devcontainer: the same Python and uv with user dev (UID 1000). Claude Code, git, just and dev-kit
# come from the dev-kit feature (.devcontainer/devcontainer.json). The environment lives outside
# the workspace (UV_PROJECT_ENVIRONMENT), so a .venv from elsewhere never gets in the way. It
# exists, empty, from the start: the Python extension of VS Code looks for the interpreter when it
# starts and does not look again, so Run and Debug would find none after just install had created
# it. just install (uv sync) fills it.
FROM base AS dev
RUN useradd --create-home --uid 1000 --shell /bin/bash dev
ENV UV_PROJECT_ENVIRONMENT=/home/dev/.venv
USER dev
RUN uv venv /home/dev/.venv

# The app: user spotify-playlist-backup (UID 1000, so a bind-mounted data directory can belong to
# the user who owns it on the host), state in /data, /healthz on port 8000. VERSION labels the
# image when a build sets it (CI); the app itself reports the version from its package metadata at
# /healthz. The labels replace those of the uv base image, including its revision and creation
# date.
FROM base AS app
ARG VERSION=dev
LABEL org.opencontainers.image.title=spotify-playlist-backup \
    org.opencontainers.image.description="Archives Spotify playlists on a schedule into dated private copies" \
    org.opencontainers.image.licenses=MIT \
    org.opencontainers.image.url=https://github.com/KebapBoy/spotify-playlist-backup \
    org.opencontainers.image.source=https://github.com/KebapBoy/spotify-playlist-backup \
    org.opencontainers.image.version=$VERSION \
    org.opencontainers.image.revision="" \
    org.opencontainers.image.created=""
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin spotify-playlist-backup \
    && mkdir /data \
    && chown spotify-playlist-backup:spotify-playlist-backup /data
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 \
    SPOTIFY_PLAYLIST_BACKUP_DATA_DIR=/data \
    SPOTIFY_PLAYLIST_BACKUP_HOST=0.0.0.0 SPOTIFY_PLAYLIST_BACKUP_PORT=8000
USER spotify-playlist-backup
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
CMD ["spotify-playlist-backup"]
