# Architecture

From the outside to the inside, in the levels of the [C4 model](https://c4model.com). A change that makes one of these
diagrams wrong also changes the diagram, in the same pull request.

Any project can use it. [EdgeSimPy.WEB](https://github.com/ArielMAJ/EdgeSimPy.WEB.Sys/blob/main/docs/architecture.md) is one of them.

## 1. Context

```mermaid
flowchart LR
    project["Server of a project"] -->|"send this email, with the key of the project"| notifications["ARTA.Notifications<br/><i>FastAPI, this repository</i>"]
    notifications --> database[("PostgreSQL<br/><i>what was sent, without the addresses</i>")]
    notifications -->|SMTP| mail["Mail server"]
    mail --> person(["Person"])
```

## 2. Components

```mermaid
flowchart TD
    request(["Request"]) --> dependencies["dependencies, rate_limits<br/><i>which project has this key</i>"]
    dependencies --> email["entrypoints/email"]
    email --> service["EmailService<br/><i>limits, and never twice</i>"]
    service --> writer["writer, templates, languages<br/><i>language of the person, look of the project</i>"]
    service --> database[("PostgreSQL")]
    service --> server["mail_server<br/><i>the only part that knows SMTP</i>"]
    server --> mail["Mail server"]
```

A project chooses one of the templates and can only put links to its own sites, so a key can't be used to send anything
else.

## 3. How an email is sent

```mermaid
sequenceDiagram
    participant Project
    participant Notifications as ARTA.Notifications
    participant Database as PostgreSQL
    participant Mail as Mail server
    Project->>Notifications: template, address, language, link, and a key of this request
    Notifications->>Database: was it sent? Is there room in the limits?
    alt it was already sent
        Notifications-->>Project: already sent
    else
        Notifications->>Database: writes that it is being sent
        Notifications->>Mail: the email
        Notifications->>Database: sent, failed, or unknown
        Notifications-->>Project: how it went
    end
```

It is written down before it is sent. If the connection falls in the middle, nobody knows if it arrived, so it isn't
repeated: twice is worse than never, and the project can ask for another one.

### Alerts

```mermaid
sequenceDiagram
    participant SSO as ARTA.SSO
    participant Notifications as ARTA.Notifications
    participant Database as PostgreSQL
    participant Vercel
    participant Owner as Who takes care of the platform
    SSO->>Notifications: a new account
    Notifications->>Database: its number, and what the email will say
    loop every 15 minutes
        Vercel->>Notifications: check
        Notifications->>Database: which accounts are due?
        Notifications->>Owner: one email, or one for each batch
        Notifications->>Database: deletes what was said about them
        Notifications->>Vercel: requests and errors of each project
        Notifications->>Database: remembers them for 7 days
        opt much more than usual, or many errors
            Notifications->>Owner: a spike, once in some hours
        end
    end
```

Who signs up never waits for this email.

## 4. Data

The emails that were sent are in `emails`: the project, the template, the key of the request, the status, and a hash of the address. The
address, the name and the link aren't kept.

The alerts have their own tables: `alert_settings` has each change of the rules, `signups` one line for each account, `traffic` and `checks` the last 7 days of use, and `spikes` what was already told.

## 5. From a change to production

```mermaid
flowchart LR
    branch["Branch"] -->|"pull request, tests"| dev
    dev -->|"release pull request, tests with the whole system"| main
    main --> vercel["Vercel"]
    main --> tag["Tag and GitHub release"]
```
