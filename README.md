# JobHunter

An open-source, **LLM-agnostic** assistant that helps you decide which jobs are worth your time and prepares your applications. 

**It never submits anything.** You review every output and apply yourself.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Ankitha-Kulkarni/JobSeek---Ultimate-Job-hunter-app)

After deploying, copy `JOBHUNTER_ACCESS_TOKEN` from the service's **Environment** tab and enter it in **Setup → Access code**. See [DEPLOY.md](DEPLOY.md).

## What it does

1. Reads your CV and preferences (`profile.yaml`).
2. Takes job postings from a folder of files or a public Greenhouse board.
3. Runs a cheap keyword **prefilter** (no LLM cost), then scores the rest **0-5** with an LLM using a transparent rubric:
   skills match (40%), role fit (20%), logistics fit (20%), growth/interest (20%). Weights are configurable and the overall score is computed in code, not by the LLM.
4. Jobs under your threshold (default 4.0) are marked **skip**, with the reason. Any deal-breaker caps the score at 2.0.
5. For jobs worth applying to (`--prep`): a tailored CV (plus a diff against your original so you can catch anything invented), draft answers to common questions, and a recruiter message.
6. Tracks your funnel in a local SQLite database (new, applied, interview, offer, ...).

## Why not LinkedIn scraping / auto-apply?

LinkedIn's terms prohibit scraping and bots, and accounts get restricted. JobHunter instead uses public job-board APIs and
lets you paste/save postings (including ones you find on LinkedIn) as `.md`/`.txt` files. Human review before sending also produces better applications than bulk auto-apply.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # add ",pdf" if your CV is a PDF: pip install -e ".[pdf,dev]"

cp config.example.yaml config.yaml
cp profile.example.yaml profile.yaml
cp examples/cv.md cv.md
mkdir -p jobs && cp examples/jobs/*.md jobs/

jobhunter run --prep             # works offline with the built-in mock model
jobhunter status
```

Output goes to `output/`:

```
output/ranked_jobs.csv
output/tracker.db
output/applications/<job-id>/{tailored_cv.md, tailored_cv.diff, answers.md, recruiter_message.txt, score.json}
```

## Web interface

```bash
pip install -e ".[web]"
jobhunter serve        # http://127.0.0.1:8000
```

A plain HTML/JS frontend (no build step, no framework) served by FastAPI. Everything you enter stays in your
browser; the server is stateless. See [DEPLOY.md](DEPLOY.md) for Docker, Render, Fly.io, Railway and VPS steps.

## Using a real model

Edit `config.yaml` (model strings use [LiteLLM](https://github.com/BerriAI/litellm) format) and export the provider key:

```yaml
llm:
  scoring: { model: anthropic/claude-sonnet-4-6 }
  writing: { model: anthropic/claude-sonnet-4-6 }
# local & private: ollama/llama3.1   |   openai/gpt-4o   |   gemini/<model-name>
```

```bash
export ANTHROPIC_API_KEY=...     # or OPENAI_API_KEY / GEMINI_API_KEY; Ollama needs none
```

You can use a cheap/local model for scoring and a stronger one for writing. Model names change over time; check your provider's docs.

## Getting jobs

```bash
jobhunter fetch --board <greenhouse-board-token> --out jobs     # public Greenhouse API
```

Or save any posting as a file in `jobs/`:

```
# Job Title
Company: Acme
Location: Bengaluru
URL: https://...

(paste the description)
```

## Tracking

```bash
jobhunter status
jobhunter status --mark <job-id> applied
```

## Customizing

- **Prompts:** `jobhunter/prompts/*.md`, or set `prompts_dir` in `config.yaml` to override them without touching the code.
- **Rubric weights / threshold:** `config.yaml`.
- **New job source:** add a module in `jobhunter/sources/` returning `list[Job]` (Lever, Ashby, RSS, ...).
- **New LLM backend:** subclass `LLMClient` and implement `generate()`. Structured (JSON) output, validation and retries are handled once in the base class so every model behaves the same.

## Tests

```bash
pytest
```

The tests use a mock LLM client, so no API key is needed.

## Privacy

Everything runs locally. Your CV is only sent to the model provider you configure (none if you use Ollama).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem, see [SECURITY.md](SECURITY.md).

## License

MIT
