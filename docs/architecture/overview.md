# Architecture overview

Only the parts marked **implemented** exist. Everything else is planned.

## 1. System

```mermaid
flowchart LR
  user([User]) --> web["Web app (implemented: documents and their text)"]
  web --> api["API (implemented: health checks, schemas, upload, reading status, fields found by rules and Gemini)"]
  api --> db[("PostgreSQL (implemented: schemas, documents, text, job queue)")]
  api --> files[("File storage (implemented: local folder)")]
  worker["Worker (implemented: reads digital PDFs)"] --> db
  worker --> files
  api -->|"on request, off by default"| gemini["Gemini (implemented: missing invoice fields)"]
  worker -.planned.-> providers["OCR, models"]
```

One codebase and one backend (a modular monolith). The worker runs the same code in a second process and takes jobs from queue tables in PostgreSQL.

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
- See [schemas](schemas.md), [document upload](documents.md), [reading](reading.md) and [fields](fields.md) for what is implemented.

## 3. Document processing flow (partly implemented)

```mermaid
flowchart LR
  upload["Upload and verify file (implemented)"] --> read["Parse digital PDFs (implemented) or OCR"] --> layout[Layout and tables]
  layout --> extract["Extract to schema: rules, models, LLM"]
  extract --> validate[Validate and score confidence]
  validate --> review[Human review and correction] --> export[Export]
```

## 4. Asynchronous processing (implemented for reading)

```mermaid
sequenceDiagram
  participant W as Caller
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

Jobs must be safe to run more than once. The queue is Procrastinate; see [ADR 0008](../decisions/0008-job-queue.md).

## 5. Local and cloud boundaries

| Concern | Local (now) | Cloud (later, not designed) |
|---|---|---|
| API and worker | native processes | a compute service such as ECS/Fargate |
| Database | native PostgreSQL | RDS PostgreSQL |
| Documents | local folder | S3 |
| Secrets | `.env` | managed secret store |

Core logic must not depend on a cloud SDK. ECS/Fargate runs container images, while local development uses no Docker, so cloud packaging is an open decision.
