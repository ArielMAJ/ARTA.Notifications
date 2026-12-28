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
| `login-code` | None. `code` is what the person writes in the page that asked for it |
| `login-connected` | Optional, to the page of the account. `item.name` is what was connected, as in "Google" |
| `shared-with-you` | Needed. `from_name` is who shared it, and `item` is what |
| `approval-requested` | Needed. `from_name` is who asked, and `item` is what for |
| `trial-started` | Needed, to where the plan can be cancelled. `trial` has the plan, the day and the amount of the first payment, and the next ones |

| Answer | Meaning |
| --- | --- |
| 200 `sent` or `already_sent` | The mail server took it, now or before |
| 409 | The same request is being sent now, or nobody knows if it was sent |
| 422 | Something is wrong, such as a link to another site or colors that are hard to read |
| 429 | Too many emails, to this address or in total |
| 502 | Not sent. Repeat it with the same `idempotency_key` |
| 504 | The mail server went silent, so it may have been sent. A new `idempotency_key` sends another one |

### What it is about

`item` makes an email say what was shared, instead of "something":

```json
"from_name": "Bia Lima",
"item": {
  "kind": { "en": "an algorithm", "pt-BR": "um algoritmo", "es": "un algoritmo" },
  "name": "Best fit"
}
```

"Bia Lima shared an algorithm with you: Best fit". The `kind` goes in the middle of a text, so it has its article, in each language. Both are optional. A name that could pass for a link is left out.

### Languages

Every email exists in English (`en`), Brazilian Portuguese (`pt-BR`) and Spanish (`es`). Send the `language` of who gets the email:

```json
"language": "pt-BR"
```

`pt-PT` gets Portuguese and `es-MX` gets Spanish. Without a `language`, or with one that doesn't exist here, it is the `language` of the project in `PROJECTS`, and then English.

To add one, copy a file of [src/languages](src/languages) and translate it. The tests say if something is missing.

### Colors

Each project has a `color`, or a whole `palette`, in `PROJECTS`. A request can also send a `palette`, which changes only that email:

```json
"palette": {
  "accent": "#0f766e",
  "background": "#ecf5f3",
  "surface": "#ffffff",
  "text": "#12302c",
  "muted": "#4c6662",
  "dark": { "accent": "#5eead4", "background": "#0b1614", "surface": "#13211e" }
}
```

| Color | Where |
| --- | --- |
| `accent` | The button, the letter of the project and the line over the card. The text over it is white or black, whichever is readable |
| `background`, `surface` | Behind the card, and the card |
| `text`, `muted` | The text, and the small text |
| `dark` | The same ones for people who use dark mode, in the mail apps that support it |

All of them are optional, as `#rrggbb`. What is missing comes from the project, and then from the defaults. A text that would be hard to read over its background (contrast under 4.5) is refused with a 422.

**The same `idempotency_key` never sends twice**, even with many requests at once.

`GET /mail-server` says if the mail server takes the user and password, without sending anything.

## Emails of other apps

A project in `SPEAK_FOR_APPS` can send emails of apps that aren't in `PROJECTS`, with their name, and links only to their address. ARTA.SSO does it for the apps registered in the backoffice, so a new app needs nothing here:

```json
"app": { "name": "My app", "url": "https://my-app.example.com" }
```

The app has to be in a subdomain of `APPS_DOMAIN`, with `https`. Any other gets a 403. An address that is already in the `origins` of the project needs none of this, and keeps the name and look that the project has here.

## Reports

`POST /reports` is for what a service tells who takes care of it, such as each new account of [ARTA.SSO](https://github.com/ArielMAJ/ARTA.SSO). The project writes the whole text, so it only goes to addresses in the settings of this service: without `to`, to `REPORTS_TO`, and with it, to one in the `reports_to` of that project. Any other gets a 403.

```json
{
  "to": "owner@example.com",
  "sender": "My service",
  "subject": "New account in My app",
  "title": "New account in My app",
  "text": "It is number 1.",
  "parts": [{ "title": "1. Ana Souza", "rows": [["App", "My app"]] }],
  "link": "https://app.example.com/alerts",
  "button": "Open the alerts",
  "ending": "You get this because you take care of My app.",
  "idempotency_key": "signups:1-1"
}
```

The answers are the ones of `/emails`. Reports never use more than half of `MAX_PER_HOUR` and `MAX_PER_DAY`, so that a new password always has room.

## What it keeps

One line for each email: which project and template, when, how it ended, and a hash of the address, to count. Links and addresses are never saved or logged.

## Settings

Everything is in [.env.example](.env.example). On a server, `PROJECTS` and `SMTP_PASSWORD` are secrets.

A project can have `api_key_sha256`, the SHA-256 of its key, in the place of `api_key`. Put those in `MORE_PROJECTS`: it has no secret, so it doesn't have to be one on the server, and adding a project doesn't need the keys of the others.

Always make the keys with a secure random generator, and never make one up. This service only gets the hash of those, so it can't tell when a key is weak.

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
