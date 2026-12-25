# ARTA.Notifications

Sends the emails of any ARTA project. Each project has its own key, name and look, and can only put links to its own sites.

Only other services call it, never a browser. It works with any mail server (SMTP).

How the parts fit together: [docs/architecture.md](docs/architecture.md).

## Send an email

```sh
curl http://localhost:3006/emails -H "API-KEY: $KEY" -H "Content-Type: application/json" -d '{
  "template": "reset-password",
  "to": "ana@example.com",
  "name": "Ana Souza",
  "link": "https://my-app.com/reset-password#token=...",
  "expires_in_minutes": 60,
  "idempotency_key": "3f0c5a52-8f0e-4b6e-9d5c-0a4f7f6f3c11"
}'
```

| Template | Link |
| --- | --- |
| `confirm-email` | Needed |
| `reset-password` | Needed |
| `password-changed` | Optional, to where a person who didn't do it can act |
| `shared-with-you` | Needed. `from_name` is who shared it |
| `approval-requested` | Needed. `from_name` is who asked |

| Answer | Meaning |
| --- | --- |
| 200 `sent` or `already_sent` | The mail server took it, now or before |
| 409 | The same request is being sent now, or nobody knows if it was sent |
| 422 | Something is wrong, such as a link to another site |
| 429 | Too many emails, to this address or in total |
| 502 | Not sent. Repeat it with the same `idempotency_key` |
| 504 | The mail server went silent, so it may have been sent. A new `idempotency_key` sends another one |

**The same `idempotency_key` never sends twice**, even with many requests at once.

`GET /mail-server` says if the mail server takes the user and password, without sending anything.

## What it keeps

One line for each email: which project and template, when, how it ended, and a hash of the address, to count. Links and addresses are never saved or logged.

## Settings

Everything is in [.env.example](.env.example). On a server, `PROJECTS` and `SMTP_PASSWORD` are secrets.

To use another mail server, change only the `SMTP_*` settings. The password never travels without encryption.

`MAX_PER_HOUR` and `MAX_PER_DAY` are for all projects together, as they share the mail server.

## Run it

Needs Python 3.12, Poetry and Docker. Copy `.env.example` to `.env`, and `.env.docker.example` to `.env.docker`, then:

```sh
make install
make up-database migrate
make run
make test
```

The emails appear in http://localhost:8025 instead of being sent.

On Vercel, each new version updates the database by itself before its first request. The database needs `DATABASE_ENABLE_CONNECTION_POOLING=false` with Neon.
