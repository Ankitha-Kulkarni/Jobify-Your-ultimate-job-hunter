# Contributing

```bash
pip install -e ".[web,dev]"
pytest
```

- Tests use the mock model, so no API key is needed.
- Never commit a real CV, profile or API key.
- The app must never submit applications on a user's behalf.
- Ideas: Lever/Ashby sources, embedding-based prefilter, resume PDF export, better CV-diff review.
