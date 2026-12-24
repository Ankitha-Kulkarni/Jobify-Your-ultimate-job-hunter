# Deploying JobHunter

The web app is a single stateless container: FastAPI serves the API and the static frontend.
There is no database. Your CV, jobs and scores live in each user's browser (localStorage).
Nothing is written on the server.

## 0. Try it locally first

```bash
pip install -e ".[web,dev]"
pytest
jobhunter serve            # http://127.0.0.1:8000  (model "mock" works with no API key)
```

Or with Docker:

```bash
docker build -t jobhunter .
docker run --rm -p 8000:8000 jobhunter
```

## 1. Decide: personal or public

| | Personal (recommended to start) | Public, bring-your-own-key |
|---|---|---|
| Access code | Set `JOBHUNTER_ACCESS_TOKEN` | Leave unset |
| Provider API key | Either set it on the server (e.g. `ANTHROPIC_API_KEY`) or paste it in the UI | Paste in the UI only. Server keys are ignored when there is no access code |
| Risk | Low | Server sees visitors' CVs in transit. Say so in a privacy note, use HTTPS only |

## 2. Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `JOBHUNTER_ACCESS_TOKEN` | Shared access code required for every `/api` call | unset (open) |
| `JOBHUNTER_RATE_LIMIT` | Max API requests per minute per IP | `60` |
| `JOBHUNTER_ALLOWED_PREFIXES` | Which model strings are allowed | `mock,anthropic/,openai/,gemini/` |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` | Server-side provider key (personal deployments only) | unset |
| `JOBHUNTER_ALLOW_SERVER_KEYS` | Set to `1` to use server-side keys with no access code (local use only) | unset |
| `PORT` | Listen port (most hosts set this) | `8000` |

## 3A. Render (easiest, has a free tier)

1. Push this project to a GitHub repo (make sure `.env`, `profile.yaml`, `cv.md` are not committed. `.gitignore` already covers them).
2. On render.com: **New → Blueprint** → select the repo. It reads `render.yaml` and builds the Dockerfile.
3. When it's live, open **Environment** to copy the generated `JOBHUNTER_ACCESS_TOKEN`.
4. (Optional) add `ANTHROPIC_API_KEY` there if you want the server to hold the key.
5. Visit your `https://<name>.onrender.com`, enter the access code in **Setup → Access code**.

Free instances sleep when idle, so the first request after a break can take about a minute.
For a public bring-your-own-key site, delete the `JOBHUNTER_ACCESS_TOKEN` entry from `render.yaml` before deploying.

## 3B. Fly.io

```bash
fly launch --no-deploy          # detects the Dockerfile; accept defaults, internal port 8000
fly secrets set JOBHUNTER_ACCESS_TOKEN="$(openssl rand -hex 16)"
fly deploy
fly open
```

## 3C. Railway

New Project → Deploy from GitHub repo → it builds the Dockerfile. Add variables from the table above, then **Generate Domain** under Settings → Networking.

## 3D. Your own server (VPS) with HTTPS

```bash
docker build -t jobhunter .
docker run -d --name jobhunter --restart unless-stopped -p 127.0.0.1:8000:8000 \
  -e JOBHUNTER_ACCESS_TOKEN="choose-a-long-random-code" jobhunter
```

Put Caddy in front for automatic HTTPS (`/etc/caddy/Caddyfile`):

```
jobs.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Point your domain's A record at the server, then `sudo systemctl reload caddy`.

## 4. After deploying

- Open `/healthz`, it should return `{"ok": true, ...}`.
- In the UI, run a job with model `mock` first, then switch to a real model and key.
- Always serve over HTTPS (all the hosts above do this by default).
- Updating: push to GitHub and the host redeploys, or rebuild the Docker image.

## Notes

- The in-memory rate limit is per container. If you scale to several instances, use a shared limiter or your host's/Cloudflare's rate limiting.
- Browser data is per device and per site. Clearing site data removes saved jobs, so use **Export CSV** to keep results.
- Scoring runs one request per job from the browser, so long batches never hit a host's request timeout.
