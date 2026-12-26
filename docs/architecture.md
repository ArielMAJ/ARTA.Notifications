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
else. The exception is a report, whose text is of the project, and which only goes to the addresses in its settings
(`REPORTS_TO`, or `reports_to` of the project).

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

## 4. Data

There is one table, `emails`: the project, the template, the key of the request, the status, and a hash of the address. The
address, the name and the link aren't kept.

## 5. From a change to production

```mermaid
flowchart LR
    branch["Branch"] -->|"pull request, tests"| dev
    dev -->|"release pull request, tests with the whole system"| main
    main --> vercel["Vercel"]
    main --> tag["Tag and GitHub release"]
```

## Emails of other apps

ARTA.SSO has the accounts of many apps, and each one gets emails with its own name and links. So it says which app each email is of, and this service only checks that the project can do it (`SPEAK_FOR_APPS`) and that the app is in our domain (`APPS_DOMAIN`). A new app is registered only in the backoffice.
