<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:000000,100:1a1a1a&height=180&section=header&text=fastapi-saas-starter&fontSize=38&fontColor=ffffff&animation=fadeIn" width="100%" alt="fastapi-saas-starter" />

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=20&duration=2600&pause=900&color=C0C0C0&center=true&vCenter=true&width=760&lines=FastAPI+SaaS+backend+starter;Register+%C2%B7+Login+%C2%B7+Bearer-token+auth;SQLite+repository+layer+%C2%B7+stdlib-only+core" alt="FastAPI SaaS backend starter" />

<br/>

![Python](https://img.shields.io/badge/Python-3.11%2B-000000?style=for-the-badge&logo=python&logoColor=white&labelColor=1a1a1a)
![FastAPI](https://img.shields.io/badge/FastAPI-000000?style=for-the-badge&logo=fastapi&logoColor=white&labelColor=1a1a1a)
![SQLite](https://img.shields.io/badge/SQLite-333333?style=for-the-badge&logo=sqlite&logoColor=white&labelColor=000000)
![License](https://img.shields.io/badge/License-MIT-333333?style=for-the-badge&labelColor=000000)
![Status](https://img.shields.io/badge/Status-Starter-555555?style=for-the-badge&labelColor=000000)

</div>

---

## Overview

**fastapi-saas-starter** is a small, original backend starter for a SaaS product:
user registration and login, bearer-token authentication, current-user CRUD, and a
health endpoint — built on FastAPI with SQLite storage.

The design point is a **dependency-free core**: configuration, password hashing,
signed tokens, the SQLite repository layer, and the auth service use **only the
Python standard library**. Only the HTTP layer (`api.py` / `main.py`) imports
FastAPI, so the core is import-safe and unit-testable with zero installs, and every
security-relevant step is short, readable code instead of a black box.

> **Honest scope:** this is a starter / learning foundation, not a production
> identity system. See [Security notes](#security-notes) before deploying it
> anywhere real.

## Features

- **App factory** — `create_app(settings, repository)` with injectable config and
  storage, which keeps tests isolated and avoids global state.
- **Register / login / me CRUD** — `POST /auth/register`, `POST /auth/login`,
  `GET|PATCH|DELETE /users/me`, plus `GET /health`.
- **Password hashing** — PBKDF2-HMAC-SHA256 via `hashlib.pbkdf2_hmac`, per-password
  random salt (`secrets`), self-describing stored format, constant-time verification.
- **JWT-style bearer tokens** — `header.payload.signature` with HMAC-SHA256
  (`hmac`/`hashlib`/`base64`, HS256-like), pinned algorithm, `exp` enforcement,
  tamper and wrong-secret rejection.
- **SQLite repository layer** — stdlib `sqlite3`, all SQL in one module, normalized
  unique emails, pagination, typed exceptions (`DuplicateEmailError`,
  `UserNotFoundError`).
- **Config via environment** — `SECRET_KEY`, `DATABASE_PATH`, `TOKEN_TTL_SECONDS`,
  `PBKDF2_ITERATIONS`, `APP_NAME`; no secrets in code (dev default is labeled).
- **Tests that always run** — password/token/db/service unit tests need no installs;
  `TestClient` API tests run automatically when FastAPI is present
  (`pytest.importorskip` guards them otherwise).

## Quickstart

Requires Python 3.11+.

```bash
git clone https://github.com/OsamehCode/fastapi-saas-starter.git
cd fastapi-saas-starter

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -e ".[dev]"

# Set a real secret (any long random string). Never deploy with the dev default.
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DATABASE_PATH="app.db"

uvicorn fastapi_saas_starter.main:app --reload
```

Then open the interactive docs at <http://127.0.0.1:8000/docs>, or check health:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok","app":"fastapi-saas-starter","version":"0.1.0"}
```

Run the tests:

```bash
python -m pytest -q
```

## API endpoints

| Method   | Path             | Auth   | Description                                             |
|----------|------------------|--------|---------------------------------------------------------|
| `GET`    | `/health`        | —      | Liveness: status, app name, version                     |
| `POST`   | `/auth/register` | —      | Create account → `201` with user + bearer token (`409` if email taken) |
| `POST`   | `/auth/login`    | —      | Verify credentials → user + bearer token (`401` on failure) |
| `GET`    | `/users/me`      | Bearer | Current user's profile                                  |
| `PATCH`  | `/users/me`      | Bearer | Update `display_name` and/or `email`                    |
| `DELETE` | `/users/me`      | Bearer | Delete own account → `204`; the token stops working     |

## Usage example

```bash
# Register (returns an access_token)
curl -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"ada@example.com","password":"correct horse battery","display_name":"Ada"}'

# Log in
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"ada@example.com","password":"correct horse battery"}'

# Use the token
curl http://127.0.0.1:8000/users/me \
  -H "Authorization: Bearer <access_token>"

curl -X PATCH http://127.0.0.1:8000/users/me \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"display_name":"Ada Lovelace"}'
```

Or embed it in Python:

```python
from fastapi_saas_starter.api import create_app
from fastapi_saas_starter.config import Settings
from fastapi_saas_starter.db import UserRepository

app = create_app(
    settings=Settings.from_env(),            # reads SECRET_KEY etc.
    repository=UserRepository("app.db"),     # or ":memory:" in tests
)
```

## Configuration

| Variable            | Default                  | Meaning                                   |
|---------------------|--------------------------|-------------------------------------------|
| `SECRET_KEY`        | dev-only placeholder     | Token-signing secret — **set this**       |
| `DATABASE_PATH`     | `app.db`                 | SQLite file (`:memory:` allowed)          |
| `TOKEN_TTL_SECONDS` | `3600`                   | Bearer-token lifetime                     |
| `PBKDF2_ITERATIONS` | `260000`                 | Password-hashing work factor              |
| `APP_NAME`          | `fastapi-saas-starter`   | Display name in `/health` and API docs    |

## Project structure

```text
fastapi-saas-starter/
├── src/fastapi_saas_starter/
│   ├── __init__.py     # version only — importing the package needs no FastAPI
│   ├── config.py       # Settings.from_env()            (stdlib only)
│   ├── security.py     # PBKDF2 passwords, signed tokens (stdlib only)
│   ├── db.py           # SQLite UserRepository           (stdlib only)
│   ├── services.py     # AuthService register/login      (stdlib only)
│   ├── api.py          # create_app() factory + routes   (FastAPI)
│   └── main.py         # uvicorn entry point: fastapi_saas_starter.main:app
├── tests/
│   ├── test_security.py  # hashing + token sign/verify/expiry/tamper
│   ├── test_db.py        # repository CRUD
│   ├── test_services.py  # register/login rules + config
│   └── test_api.py       # TestClient flows (skipped without FastAPI)
├── .github/workflows/ci.yml   # pytest on Python 3.11 / 3.12
├── pyproject.toml
└── LICENSE             # MIT
```

## Security notes

Read this before using the starter beyond local development:

- **It is a starter, not a production auth library.** The token code implements the
  JWT HS256 *shape* with stdlib `hmac`/`hashlib`/`base64` so it can be read end to
  end. For production, prefer maintained libraries: **PyJWT** for tokens and
  **argon2-cffi / pwdlib** (or passlib) for password hashing.
- **Change the secret.** If `SECRET_KEY` is unset, a public development default is
  used and anyone can forge tokens. Always set a long random `SECRET_KEY` via the
  environment; never commit it (`.env` and `*.db` are git-ignored).
- **Tokens are stateless and not revocable** before expiry (except by deleting the
  user or rotating the secret). A real SaaS needs refresh tokens, revocation,
  password reset, email verification, rate limiting / lockout, and HTTPS.
- Login errors are deliberately identical for unknown email vs. wrong password,
  and password/token comparisons are constant-time — but there is **no rate
  limiting** in this starter, so add it at the edge or in middleware.
- SQLite is fine for a starter and small single-instance deployments; plan a move
  to PostgreSQL (the repository layer is the only module that would change) before
  scaling horizontally.

## Roadmap

- [ ] Refresh tokens + logout/revocation
- [ ] Password reset and email-verification flows
- [ ] Rate limiting on auth endpoints
- [ ] PostgreSQL repository implementation behind the same interface
- [ ] Alembic migrations, Docker image, and a deployment guide
- [ ] Optional switch to PyJWT + Argon2 behind the same `security` API

## Author

**Osameh Zabihizadeh** — Software Engineer at Vision Vanguard, Qeshm, Iran.

- LinkedIn: <https://www.linkedin.com/in/osameh-zabihizadeh>
- GitHub: <https://github.com/OsamehCode>

## License

[MIT](LICENSE) © 2026 Osameh Zabihizadeh

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:1a1a1a,100:000000&height=110&section=footer" width="100%" alt="" />

</div>
