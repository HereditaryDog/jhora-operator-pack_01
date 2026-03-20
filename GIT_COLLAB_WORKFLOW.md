# Git Collaboration Workflow

This project should be maintained as code in a private Git repository, not as `.tgz` bundles.

## What belongs in Git

Keep these in the repository:

- `web/`
- `web_app.py`
- `pipeline_runner.py`
- `reader_runner.py`
- `quality_gate.py`
- `docker-compose.yml`
- `Dockerfile`
- prompts, tests, deployment docs, and helper scripts
- env templates only:
  - `.env.example`
  - `.env.web.example`
  - `.env.local.template`
  - `deploy/cloud/.env.cloud.example`

## What must stay local

Do not commit these:

- `.env.local`
- any real API key / password / secret
- `out/`
- `deploy/cloud/ephemeris/` PDF assets
- caches, logs, and local state

The repository `.gitignore` is set up for this split.

## Suggested repository structure

Recommended local checkout:

```text
/opt/jhora-operator-pack
```

Recommended server-local files:

- `/opt/jhora-operator-pack/.env.local`
- `/opt/jhora-operator-pack/deploy/cloud/ephemeris/`
- `/opt/jhora-operator-pack/out/`

These stay outside version control and survive `git pull`.

## Team workflow

Use normal Git collaboration:

1. Create a feature branch.
2. Commit code changes.
3. Open a PR.
4. Review and merge.
5. Pull on the target machine.
6. Rebuild containers.

Avoid editing production/test instances by hand unless you are immediately codifying the same change back into Git.

## First-time setup

Add a remote once:

```bash
git remote add origin <repo-url>
git fetch origin
```

If the remote already has history, re-align explicitly before pushing. Do not force-push local state without checking divergence.

For the first server bootstrap, prefer:

```bash
bash deploy/web-instance/bootstrap.sh <repo-url>
```

## Update flow on a server

From the checked-out project:

```bash
bash scripts/server_update.sh
```

If you are not using the HTTPS proxy profile:

```bash
bash scripts/server_update.sh --no-proxy
```

## Safe release checklist

Before pushing:

```bash
bash scripts/repo_safety_check.sh
pytest -q
```

Before rebuilding on a server:

```bash
test -f .env.local
test -d deploy/cloud/ephemeris
docker compose config >/dev/null
```

## Why this is better than `.tgz`

Git-based deployment gives you:

- change history
- diff visibility
- branch/PR workflow
- reproducible updates
- lower risk of overwriting local configuration
- easier rollback and debugging

`.tgz` should only be treated as an emergency transport format, not the main release channel.
