# Contributing to Simposter

Thanks for considering a contribution! Simposter is a small, mostly solo-maintained project, so contributions of any size — bug fixes, features, docs — are genuinely appreciated.

## Before you start

- **Bug fixes / small changes** — feel free to open a PR directly.
- **New features / larger changes** — please open an issue first (use the [Feature Request template](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/.github/ISSUE_TEMPLATE/feature_request.yml)) so we can talk through the approach before you put time into it.

## Development setup

```bash
# Backend
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8003

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
```

Or `cd frontend && npm install && npm run dev:full` to run both concurrently in one terminal.

See [Install → Local development](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/docs/getting-started/install.md#local-development-no-docker) for the full local dev setup, and [Architecture](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/docs/developers/architecture.md) for how the backend, frontend, and rendering pipeline fit together.

## Before opening a PR

- **Type-check the frontend**: `cd frontend && npx vue-tsc --build --force` (`--noEmit` alone checks nothing here)
- **Build the frontend**: `cd frontend && npx vite build`
- **Import-check the backend**: `python -c "import backend.main"`
- **Run the tests**: `pip install -r requirements-dev.txt`, then run the files that cover your change, for example `python tests/test_design_preset.py`
- **Check the version numbers agree**: `python scripts/check_version.py`
- **Actually test the feature** — preview, save, and (if relevant) send-to-Plex — not just that the code compiles or type-checks

## Docs

The docs site is built with [MkDocs Material](https://squidfunk.github.io/mkdocs-material/) from the `docs/` folder and `mkdocs.yml`. To preview it while you write:

```bash
pip install -r docs/requirements.txt
mkdocs serve
```

Then open `http://127.0.0.1:8000`. `mkdocs build --strict` fails on a broken link or a page missing from the nav, the same check the docs workflow runs. A new page goes in the `nav:` list in `mkdocs.yml`.

The live site has two versions with a picker at the top: docs pushed to `main` publish **stable** (the default) and docs pushed to `webui-overhaul-dev` publish **dev**. The docs workflow does this with [mike](https://github.com/jimporter/mike) on the `gh-pages` branch, so don't edit that branch by hand.

## Versioning a change

If your change is user-facing (a fix or a feature — not a docs-only or pure-refactor change), bump the version alongside it:

1. Bump `frontend/src/version.ts`
2. Add an entry to `CHANGELOG.md` — technical detail: what broke/changed, why, and how it was fixed
3. Add a matching entry to `frontend/src/releaseNotes.ts` — user-facing, shown in the app's changelog modal, keep it short and non-technical

Keep each version bump to one logical change. It's easier to review, and easier to revert if something turns out to be wrong.

## Code conventions

- Match the existing style in the file you're editing over introducing a new pattern.
- Any new endpoint that fetches a user-supplied URL server-side must go through the existing SSRF guards in `backend/middleware/validation.py` — don't write a new ad-hoc `requests.get(user_url)`.
- Any new credential/API-key field needs to be added to `SECRET_FIELD_PATHS` in `backend/config.py`, or it'll be returned in plaintext by settings endpoints and included in database exports.
- Final-output JPEG encodes (posters/logos actually sent to Plex or saved to disk) must set `subsampling=0` — Pillow's default 4:2:0 chroma subsampling produces visible color bleeding around saturated edges like clearlogos and badges.
- Simposter's login is optional and off by default (self-hosted, trusted-network model; see [Security and login](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/docs/reference/security.md)). Discuss auth changes in an issue first.

## Reporting bugs / requesting features

Use the issue templates — they ask for the details (version, deployment method, logs) that make bugs much faster to track down.
