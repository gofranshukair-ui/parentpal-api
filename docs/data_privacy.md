# ParentPal — Data Privacy and Compliance

ParentPal handles sensitive information: parent account credentials, child profiles, conversation history, and free-text descriptions of urgent parenting situations. This document describes how the system collects, stores, processes, and protects that data — and how those practices map to regulatory expectations and platform store requirements.

---

## Data We Handle

### Account data

| Data element | Storage | Purpose |
|--------------|---------|---------|
| Email address | `users.email` (unique, indexed) | Authentication, account recovery |
| Password | `users.hashed_password` (bcrypt) | Authentication — never stored in plaintext |
| Full name (optional) | `users.full_name` | Profile display |
| Account status | `users.is_active` | Access control |
| Timestamps | `users.created_at`, `users.updated_at` | Audit |

### Child profile data

| Data element | Storage | Purpose |
|--------------|---------|---------|
| Child name | `child_profiles.name` | Personalization in AI prompts |
| Age in months | `child_profiles.age_months` | Developmentally appropriate guidance |
| Preferences | `child_profiles.preferences` (JSON) | Context for AI responses |
| Focus areas | `child_profiles.development_focus_areas` (JSON) | Targeted guidance topics |

Child profiles are **owned by a parent account** (`user_id` foreign key). They are not shared across users.

### Interaction data

| Data element | Storage | Purpose |
|--------------|---------|---------|
| Guidance questions | `conversations.question` | Parent Q&A history |
| Guidance responses | `conversations.response_payload` (JSON) | Stored structured AI output |
| SOS situation category | `sos_guidance_requests.situation_category` | SOS request classification |
| SOS user description | `sos_guidance_requests.user_description` | Optional free-text context |
| SOS responses | `sos_guidance_requests.response_payload` (JSON) | Stored structured AI output |
| Retrieval confidence | `sos_guidance_requests.retrieval_confidence` | Quality and safety audit |

### AI usage metadata

Both `conversations` and `sos_guidance_requests` store:

- Model name
- Token counts (prompt, completion, total)
- Latency (milliseconds)
- Estimated cost (USD)

This metadata supports billing, observability, and audit — it does not include raw model internals.

### Knowledge base (non-user data)

Curated documents in `knowledge_documents` and their embeddings in `knowledge_embeddings` are **shared, non-personal content** ingested from controlled JSONL datasets. They do not contain user information.

---

## Data Flow

```mermaid
flowchart LR
    subgraph UserDevice["Parent Device"]
        APP[ParentPal App]
    end

    subgraph ParentPalAPI["ParentPal API"]
        AUTH[JWT Auth]
        API[FastAPI Services]
        DB[(PostgreSQL)]
    end

    subgraph ThirdParty["Third-Party Processors"]
        OPENAI[OpenAI API]
    end

    APP -->|HTTPS + JWT| AUTH
    AUTH --> API
    API --> DB
    API -->|Prompts + embeddings| OPENAI
```

When a parent asks for guidance or SOS help:

1. The mobile app sends an authenticated HTTPS request.
2. The API loads the parent's data from PostgreSQL (child profile, if referenced).
3. For AI features, a **constructed prompt** (not the full database) is sent to OpenAI.
4. The response is normalized, stored in PostgreSQL, and returned to the client.

OpenAI receives only what is necessary for the specific request — not the entire user database.

---

## Security Controls

### Authentication

- **JWT tokens** with configurable expiry (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 60)
- **bcrypt** password hashing with per-password salt
- **OAuth2 Bearer** scheme; tokens validated on every protected endpoint
- Minimum JWT secret length enforced (32 characters)

### Authorization

- All child profiles, conversations, and SOS requests are scoped to the authenticated user
- Cross-user resource access returns **404** (not 403) to prevent enumeration
- Child deletion cascades to conversations; SOS requests retain history with `child_id` set to NULL

### Transport and infrastructure

- Production deployments should terminate TLS at a reverse proxy or load balancer
- CORS is restricted in non-development environments (`allow_origins=[]` in production)
- Database credentials loaded from environment variables, not source code
- `.env` files excluded from version control; `.env.example` provides a sanitized template

### Secrets management

| Secret | Handling |
|--------|----------|
| `JWT_SECRET_KEY` | Environment variable; must be rotated in production |
| `OPENAI_API_KEY` | Environment variable; never logged or returned in API responses |
| `POSTGRES_PASSWORD` | Environment variable; Docker Compose uses dedicated credentials |

---

## Third-Party Data Processing (OpenAI)

ParentPal uses OpenAI for:

- **Chat completions** — Guidance and SOS summarization (`gpt-4o`)
- **Embeddings** — Knowledge base vector generation (`text-embedding-3-small`)

### What is sent to OpenAI

| Feature | Data transmitted |
|---------|------------------|
| General guidance | Child name, age, preferences, focus areas, parent question |
| SOS | Situation category, optional description, child context (if provided), retrieved source document text |
| Embeddings (offline) | Curated knowledge document text (title, category, content) |

### What is not sent

- Parent email or password
- Other users' data
- Full conversation history (only the current request context)
- Database identifiers beyond what appears in constructed prompts

### OpenAI API data usage

ParentPal uses the OpenAI API for inference. Under OpenAI's API data usage policies (as of standard Business/API terms), API inputs are not used to train models by default. Production deployment should confirm the applicable Data Processing Agreement (DPA) and opt-out settings with OpenAI.

---

## Data Retention and Deletion

| Data type | Retention policy (recommended) | Deletion mechanism |
|-----------|-------------------------------|-------------------|
| User account | Until user requests deletion | Cascade delete: children, conversations, SOS requests |
| Child profile | Until parent deletes or account deleted | `DELETE /api/v1/children/{id}` or account cascade |
| Conversations | Until account deleted | Cascade on user deletion |
| SOS requests | Until account deleted | Cascade on user deletion |
| Knowledge base | Indefinite (curated content) | Admin-managed via ingest scripts |

**Right to erasure:** Deleting a user account removes all associated personal data through database foreign key cascades. A production deployment should expose this through an account deletion endpoint and document the process in the privacy policy.

---

## Compliance Mapping

This section maps ParentPal practices to common regulatory frameworks. It is guidance for product and legal review, not legal advice.

### GDPR (General Data Protection Regulation)

| Requirement | ParentPal approach |
|-------------|-------------------|
| Lawful basis | Consent at registration; legitimate interest for service delivery |
| Data minimization | Only necessary child fields collected; optional SOS description |
| Purpose limitation | Data used only for parenting guidance features |
| Storage limitation | Retention policy above; account deletion supported via cascade |
| Integrity and confidentiality | bcrypt, JWT, scoped access, env-based secrets |
| Right of access | Account and history retrievable via API (production: export endpoint) |
| Right to erasure | User deletion cascades personal data |
| Data Processing Agreement | Required with OpenAI for EU users |

### COPPA (Children's Online Privacy Protection Act)

ParentPal is a **parent-facing tool**, not a child-directed service. Parents enter information about their children; children do not create accounts or interact directly with the app. Recommended practices:

- Do not collect more child information than necessary
- Do not use child data for advertising or profiling
- Clearly disclose in privacy policy that parents provide child information
- Do not condition service on excessive child data collection

### Google Play Data Safety

For Android distribution, the following Data Safety declarations are recommended based on current backend behavior:

| Data type | Collected | Shared | Purpose | Encrypted in transit |
|-----------|-----------|--------|---------|---------------------|
| Email address | Yes | No | Account management | Yes (HTTPS) |
| Name (parent) | Optional | No | Account management | Yes |
| Name (child) | Yes | With OpenAI (in prompts) | App functionality | Yes |
| User-generated content (questions, SOS descriptions) | Yes | With OpenAI (in prompts) | App functionality | Yes |
| App activity (guidance history) | Yes | No | App functionality | Yes |
| Device or other IDs | No (backend) | — | — | — |

**Notes for Play Console submission:**

- Declare OpenAI as a third-party service that processes user data
- Indicate data is encrypted in transit
- Provide privacy policy URL covering AI processing and child data
- Mark whether users can request data deletion (recommended: yes)

### HIPAA

ParentPal is **not a covered entity** and does not provide medical services. Disclaimers explicitly state the product does not diagnose or provide emergency medical advice. If the product scope expands to clinical use, a separate compliance assessment would be required.

---

## Privacy by Design Decisions

1. **Stateless authentication** — JWTs avoid server-side session stores that expand the attack surface.
2. **User-scoped queries** — Every data access path filters by authenticated user ID.
3. **Structured AI outputs** — JSON-mode responses reduce unpredictable content and simplify validation.
4. **Retrieval over generation (SOS)** — SOS answers come from curated sources, limiting the model's ability to fabricate sensitive advice.
5. **Confidence fallback** — When retrieval is uncertain, the system defaults to conservative language rather than confident hallucination.
6. **Separate SOS and guidance paths** — Different risk profiles receive different safety treatment.
7. **No analytics SDK in backend** — The API layer does not embed third-party tracking; any mobile analytics are a separate client concern.

---

## Incident Response (Recommended)

For production operations, we recommend:

1. **Breach notification procedure** — Define timelines aligned with GDPR (72 hours) and applicable state laws.
2. **API key rotation** — Document steps for rotating `JWT_SECRET_KEY` and `OPENAI_API_KEY`.
3. **Access logging** — Extend current application logging with request IDs and IP logging (not yet implemented).
4. **Database backup encryption** — Encrypt PostgreSQL backups at rest in production deployments.

---

## Privacy Roadmap

| Initiative | Priority | Description |
|------------|----------|-------------|
| Account deletion endpoint | High | Explicit `DELETE /api/v1/auth/me` with confirmation |
| Data export endpoint | High | GDPR Article 20 portable export of user data |
| Prompt redaction logging | Medium | Log metadata without full prompt text in production |
| OpenAI zero-retention confirmation | Medium | Verify and document API data retention settings |
| Field-level encryption | Low | Encrypt sensitive free-text at rest (SOS descriptions) |
| Privacy policy generator | Low | Template aligned with actual data flows documented here |

---

## Summary

ParentPal treats privacy as a product feature, not an afterthought. Data collection is minimal, access is strictly scoped, AI processing is transparent and bounded, and the architecture supports deletion and audit. These practices provide a solid foundation for regulatory review and Google Play Data Safety submission — with clear, documented next steps for production hardening.
