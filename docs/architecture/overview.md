# Architecture overview

Only the parts marked **implemented** exist. Everything else is planned.

## 1. System

```mermaid
flowchart LR
  user([User]) --> web["Web app (implemented: shell)"]
  web --> api["API (implemented: health checks, schemas, upload)"]
  api --> db[("PostgreSQL (implemented: schemas, document records)")]
  api --> files[("File storage (implemented: local folder)")]
  api -.planned.-> queue["Job queue"]
  queue -.planned.-> worker["Worker"]
  worker -.planned.-> providers["OCR, models, LLMs"]
```

One codebase and one backend (a modular monolith). The worker will run the same code in a second process.

## 2. Component boundaries

```mermaid
flowchart TD
  http["api: HTTP"] --> domain["domain: business rules"]
  http --> infra["infrastructure: database, storage, providers"]
  infra --> domain
```

- `domain` imports no web, database or provider library. It defines the interfaces it needs; `infrastructure` implements them.
- `api` translates HTTP to domain calls and wires the pieces together.
- PDF parsing, image processing, OCR, layout, tables, extraction, post-processing, validation and AI providers are planned areas. Their interfaces get written with their first real implementation.
- `domain` holds the schema and result checks. These rules are not enforced by a tool.
- See [schemas](schemas.md) and [document upload](documents.md) for what is implemented.

## 3. Document processing flow (planned)

```mermaid
flowchart LR
  upload["Upload and verify file (implemented)"] --> read[Parse or OCR] --> layout[Layout and tables]
  layout --> extract["Extract to schema: rules, models, LLM"]
  extract --> validate[Validate and score confidence]
  validate --> review[Human review and correction] --> export[Export]
```

## 4. Asynchronous processing (planned)

```mermaid
sequenceDiagram
  participant W as Web
  participant A as API
  participant D as Database and queue
  participant K as Worker
  W->>A: upload document
  A->>D: save record and enqueue job
  A-->>W: accepted, with document id
  K->>D: take job
  K->>D: save progress and result
  W->>A: ask for status
  A-->>W: status or result
```

Jobs must be safe to run more than once. The queue technology is not yet approved; see [ADR 0008](../decisions/0008-job-queue.md).

## 5. Local and cloud boundaries

| Concern | Local (now) | Cloud (later, not designed) |
|---|---|---|
| API and worker | native processes | a compute service such as ECS/Fargate |
| Database | native PostgreSQL | RDS PostgreSQL |
| Documents | local folder | S3 |
| Secrets | `.env` | managed secret store |

Core logic must not depend on a cloud SDK. ECS/Fargate runs container images, while local development uses no Docker, so cloud packaging is an open decision.
