# Security Policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately via GitHub's
[private vulnerability reporting](https://github.com/omarahameds2010-lab/sanad-rag/security/advisories/new)
(Security tab → "Report a vulnerability"). Do not open a public issue for a
security problem.

Include what you can: the affected endpoint or file, reproduction steps, impact,
and the version or commit you tested. We aim to acknowledge reports within a few
days and will coordinate disclosure with you.

## Supported versions

This project is pre-1.0 (currently `0.4.0`). Only the latest release and the
current `main` branch receive security fixes; older tags are not maintained.

## Deployment notes

- **Change the demo API key.** `demo-key-123` appears in examples, tests and CI
  only. Deployments must set `SANAD_API_KEYS` to a long random secret (and
  `SANAD_API_KEY` in the frontend to one entry of it).
- If `SANAD_API_KEYS` is unset, API-key auth is disabled (development
  fail-open). Never run a public deployment without it.
- Rate limiting (`SANAD_RATE_LIMIT`, `SANAD_RATE_BURST`) and CORS
  (`SANAD_CORS_ORIGINS`) should be configured for your environment.
- Keep `.env` files out of version control; only the checked-in templates
  (`.env.example`, `.env.prod.example`) belong in the repository.
