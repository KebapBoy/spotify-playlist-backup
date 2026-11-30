# Development commands of spotify-playlist-backup (see AGENTS.md, "Development"). AGENTS.md, skills
# and scripts call these recipes, not the tools.

set positional-arguments
set dotenv-load

# List the recipes
default:
    @just --list

# Install the dependencies into the environment (/home/dev/.venv); creates the data directory of
# .env with the sample config.yml unless it has one
install:
    uv sync
    mkdir -p "${SPOTIFY_PLAYLIST_BACKUP_DATA_DIR:-data}"
    test -e "${SPOTIFY_PLAYLIST_BACKUP_DATA_DIR:-data}/config.yml" \
        || cp docs/sample/config.yml "${SPOTIFY_PLAYLIST_BACKUP_DATA_DIR:-data}/config.yml"

# Lint, format check, type check, tests
check: install
    uv run ruff check
    uv run ruff format --check
    uv run mypy
    uv run pytest

# Format and sort imports
fmt: install
    uv run ruff check --select I --fix
    uv run ruff format

# Run and Debug (F5) starts the same with the debugger.
# The app from the working tree with the settings of .env, /healthz at http://localhost:8000/healthz
serve: install
    uv run spotify-playlist-backup

# The one-time Spotify authorization for serve (credentials in .env); the token goes to the data
# directory
auth: install
    uv run spotify-playlist-backup-auth

# The demo: the image with the sample config.yml, /healthz at http://127.0.0.1:8080/healthz
demo:
    docker compose up --build

# Prepare a release (changelog, version, commit, tag); the devcontainer cannot push, so push it on
# the host with: dev-kit-host push spotify-playlist-backup main v<version>
release version summary:
    dev-kit release "$1" -m "$2"

# Deploy the release on origin/main and wait until /healthz reports it
deploy:
    dev-kit deploy
