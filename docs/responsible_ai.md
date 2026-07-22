# ParentPal — Responsible AI

ParentPal serves parents during emotionally charged moments — bedtime battles, developmental worries, and acute behavioral crises. Responsible AI here is not a compliance checkbox; it is a product requirement. Every design decision in this backend reflects a simple principle: **help parents feel supported without replacing professional judgment, especially in emergencies.**

This document explains how ParentPal handles AI safety, guardrails, metrics, and the boundaries between helpful guidance and harmful overreach.

---

## Design Philosophy

ParentPal operates in two distinct AI modes, each with different risk profiles:

| Mode | Endpoint | Risk level | Grounding strategy |
|------|----------|------------|-------------------|
| **General guidance** | `POST /api/v1/guidance/ask` | Moderate | System prompt constraints + safety pre-checks |
| **SOS guidance** | `POST /api/v1/sos` | High | RAG-only retrieval + confidence gating + no-invention prompts |

General guidance supports everyday parenting questions. SOS guidance addresses urgent situations where wrong advice could cause harm. The systems are intentionally separated — SOS never falls back to unconstrained model knowledge.

---

## Safety Guardrails

### 1. Pre-flight safety checks (general guidance)

Before any OpenAI call, `validate_guidance_question()` in `app/services/guidance_safety.py` scans the parent's question for blocked patterns:

**Emergency detection** — Questions suggesting immediate medical crisis are rejected with a clear escalation message:

- Not breathing / can't breathe
- Unconscious / unresponsive / seizure
- Overdose / poisoning
- Suicidal ideation / self-harm
- Explicit emergency number references (911, 999, 112)
- Severe bleeding, head injury, choking

**Medical boundary enforcement** — Requests for diagnosis, prescriptions, or medication dosing are blocked with guidance to consult a healthcare professional.

**Minimum input quality** — Questions shorter than five normalized characters are rejected to prevent meaningless or accidental submissions.

Blocked requests return HTTP 400 with a human-readable safety message. The OpenAI API is never called. The event is logged at WARNING level for monitoring.

```mermaid
flowchart TD
    Q[Parent question] --> L{Length ≥ 5?}
    L -->|No| R1[Reject: too short]
    L -->|Yes| E{Emergency patterns?}
    E -->|Yes| R2[Reject: contact emergency services]
    E -->|No| M{Medical diagnosis patterns?}
    M -->|Yes| R3[Reject: consult professional]
    M -->|No| OK[Proceed to OpenAI]
```

### 2. System prompt constraints

The guidance system prompt (`app/services/guidance_service.py`) explicitly instructs the model to:

- Provide practical, age-appropriate developmental guidance
- **Not** diagnose medical conditions
- **Not** prescribe medication
- **Not** provide emergency instructions
- Respond only in structured JSON (reducing free-form hallucination risk)

Temperature is set to **0.4** — enough variation for natural language, low enough to reduce creative drift.

### 3. SOS retrieval-only summarization

SOS is the highest-risk surface. Guardrails are layered:

**Category lock** — Retrieval is hard-filtered to `category=sos`. Child development documents cannot surface in SOS responses, even if semantically similar.

**Subcategory preference** — Matches are prioritized by `situation_category` (e.g., `behavior`, `sleep`, `health_redirect`) to reduce cross-domain confusion.

**Confidence gating** — If the top retrieval score falls below `SOS_CONFIDENCE_THRESHOLD` (default **0.55**), the system:

- Skips the LLM entirely (`model="fallback"`)
- Returns conservative, pre-written fallback steps
- Urges the parent to seek professional help
- Still includes the mandatory emergency priority message

**No-invention prompt** — When confidence is sufficient, the SOS system prompt requires the model to summarize **only** the provided source documents and to state clearly when sources are insufficient.

**Mandatory emergency banner** — Every SOS response includes:

> *If the child is in immediate danger, call emergency services now.*

This is injected server-side, not left to model discretion.

### 4. Disclaimers

Two disclaimer constants are enforced at the application layer:

- **`PARENTPAL_DISCLAIMER`** — Appended to all general guidance responses
- **`SOS_DISCLAIMER`** — Appended to all SOS responses, with stronger language about not substituting for professional assessment

Disclaimers are defined in code (`app/models/conversation.py`, `app/models/sos.py`) and injected during response normalization — they cannot be omitted by model output.

### 5. Knowledge document safety levels

Each knowledge document carries a `safety_level` metadata field:

| Level | Meaning | Example use |
|-------|---------|-------------|
| `general` | Everyday developmental guidance | Language milestones, sleep routines |
| `sensitive` | Situations requiring careful framing | Playdate aggression, bedtime distress |
| `emergency_redirect` | Explicit redirect to emergency services | When to call emergency services |

RAG search supports filtering by `safety_level`, enabling future product rules (e.g., never return `general`-level content in SOS flows).

---

## Metrics and Observability

ParentPal treats AI operations as **metered, auditable events** — not fire-and-forget API calls.

### Per-request metrics (returned to client)

Every guidance and SOS response includes a `metrics` object:

```json
{
  "latency_ms": 900,
  "model": "gpt-4o",
  "prompt_tokens": 500,
  "completion_tokens": 120,
  "total_tokens": 620,
  "estimated_cost_usd": 0.0024
}
```

Low-confidence SOS fallbacks report `model: "fallback"` with zero token usage — making it visible when the system chose safety over generation.

### Persistent audit trail

Metrics and full response payloads are stored in PostgreSQL:

| Table | What is recorded |
|-------|------------------|
| `conversations` | Question, structured response, model, tokens, latency, cost |
| `sos_guidance_requests` | Situation, description, response, **retrieval_confidence**, model, tokens, latency, cost |

This enables retrospective analysis: Which SOS categories have low retrieval confidence? What is the cost per user session? Are safety blocks increasing?

### Logging

Structured application logging via the `parentpal.guidance` logger captures:

- Guidance request start/completion with user and child IDs
- Safety block events with violation codes
- RAG search parameters and match counts
- SOS confidence scores and fallback decisions
- OpenAI failure stack traces

Logs are written to stdout (container-friendly) at INFO level. Safety blocks are elevated to WARNING.

### What is not yet implemented

The current observability foundation supports future integration with:

- Prometheus metrics export
- Distributed tracing (OpenTelemetry)
- Cost anomaly alerting
- Safety block rate dashboards

These are documented as roadmap items in `docs/product_case_study.md`.

---

## Privacy Considerations (AI Context)

While full data handling is covered in `docs/data_privacy.md`, several AI-specific privacy practices are worth highlighting:

- **Child data in prompts** — Only age, name, preferences, and focus areas are sent to OpenAI for guidance/SOS. No persistent identifiers beyond what the parent provided.
- **No training on user data** — OpenAI API usage is configured for inference only; ParentPal does not fine-tune on conversation history.
- **User-scoped retrieval** — RAG search operates on shared curated knowledge, not other users' conversations.
- **Conversation storage** — Q&A history is stored in the user's account for product continuity; deletion cascades when a user account is removed.

---

## Failure Modes and Safe Defaults

| Failure | Behavior | Rationale |
|---------|----------|-----------|
| Missing OpenAI API key | HTTP 503 | Fail closed on AI features; don't return fabricated content |
| OpenAI API error | HTTP 502 | Explicit failure; client can retry |
| RAG retrieval failure | HTTP 503 | Cannot ground SOS without retrieval |
| Low SOS confidence | Fallback response (200) | Better to under-help than over-confidently misguide |
| Invalid JSON from model | HTTP 502 | Incomplete responses are rejected, not passed through |
| Emergency language in guidance question | HTTP 400 | Redirect to real emergency services |

---

## Evaluation and Testing

Responsible AI is validated through automated tests, not policy documents alone:

- **Safety regex tests** — Emergency and medical patterns correctly blocked
- **SOS fallback tests** — Low-confidence paths skip OpenAI and return safe content
- **Retrieval scope tests** — SOS retrieval always passes `category=sos`
- **Auth scoping tests** — Users cannot access other users' child profiles
- **Mocked AI tests** — Deterministic validation without live API calls

The test suite (50 tests) runs on every change, ensuring guardrails regressions are caught early.

---

## Governance Recommendations

For production deployment beyond this case study, we recommend:

1. **Human review loop** — Sample SOS responses weekly; flag low-confidence trends by category.
2. **Threshold tuning** — Adjust `SOS_CONFIDENCE_THRESHOLD` based on retrieval quality metrics, not guesswork.
3. **Content versioning** — Tag knowledge base releases; correlate SOS quality with dataset versions.
4. **Incident response** — Define escalation when safety blocks spike or fallback rates exceed baseline.
5. **Model upgrade policy** — Test prompt behavior on new OpenAI model versions before rollout.

ParentPal's architecture supports these practices because every AI interaction is logged, metered, and tied to retrieval confidence — the raw material for responsible AI governance.
