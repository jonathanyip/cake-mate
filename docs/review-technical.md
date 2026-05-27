# Technical Architecture Review

> Independent review by a senior software architect with 15+ years of experience. Focus on simplicity, maintainability, and pragmatism.

---

## Executive Summary

**The stack is fine, but the scope is not.**

For a 1–3 dev team, Postgres + Python + MCP + Next.js is maintainable **if** you cut the MVP to a smaller core. The current design has too many modules, tools, state machines, and side effects for a first implementation.

---

## 1. Architecture Simplicity — 🟡 Important

The high-level architecture is reasonable: MCP server (writes) + FastAPI (reads) + Next.js (dashboard) + Postgres (source of truth).

**Concerns:**
- The real complexity is the **product surface area**, not the stack
- Currently: 21 modules, ~75 tools, 17 state machines, many cross-module side effects
- Two backend entry points (MCP and REST) can cause **duplicated business logic** unless both sit on top of the same service layer

**Recommendation:**
- Keep one Python codebase, one shared **domain/service layer**, with MCP adapter for writes and FastAPI adapter for reads
- Do **not** build separate logic paths for MCP and REST
- Trim MVP to 5–6 core modules: wedding settings, guests, vendors, budget, checklist, seating

---

## 2. MCP Server Design — 🔴 Critical

**~75 tools is too many for an LLM to navigate reliably.**

Tool selection quality drops when names are similar, tools overlap, and there are many low-frequency tools. You will spend a lot of time fixing "wrong tool called" and "tool argument almost right" issues.

**Good parts:**
- Naming is mostly consistent: `get_*`, `add_*`, `update_*`
- Categories are intuitive for humans

**Over-engineered parts:**
- `get_next_actions()` cross-domain scoring engine is too smart too early
- `get_planning_tips()` should be a resource/static content, not a first-class tool
- `resource://wedding/summary` duplicates `get_wedding_context()`

**Consolidation opportunities (reduce to ~20–30 tools):**
- Collapse summary tools: `get_rsvp_summary`, `get_meal_summary`, `get_dietary_summary` → one `get_guest_summary(type=...)`
- Collapse template tools: keep only `apply_template` + documentation
- Defer low-value modules entirely: music, packing, registry, gifts, accommodations, inspo

---

## 3. Database Schema — 🔴 Critical

### Duplicated state / drift risk
- `expense.amount_paid` + `payment` table
- `expense.payment_status` + `payment` table

These will drift. **Recommendation:** derive `amount_paid` and `payment_status` from `payment` rows, or maintain them transactionally.

### Soft delete everywhere
`deleted_at` on every entity will complicate every query, unique constraints, and create bugs when records "exist but not really."

**Recommendation:** use soft delete only where truly needed (guest, vendor, maybe task). Hard-delete join/derived tables.

### JSONB usage
Fine for `extra`, audit `details`, sparse/extensible fields. Dangerous if core workflows depend on it.

### Missing constraints
Need: composite tenant-safe FKs, `NOT NULL` discipline, check constraints for enums/amounts/counts, partial indexes for `WHERE deleted_at IS NULL`, uniqueness on `(wedding_id, module_name)`, `(wedding_id, name)` for meal_option/budget_category.

### `wedding_activity`
Not a performance problem at expected scale. But before/after full snapshots can become bulky. **Recommendation:** log deltas + metadata, not giant snapshots.

---

## 4. State Machines & Workflows — 🔴 Critical

**17 state machines is over-engineering for MVP.**

Many are not true state machines — they're just statuses, checklist progressions, or optional workflow hints. Trying to formalize all of them will slow implementation and testing dramatically.

The docs are already inconsistent: timeline phases and vendor status names differ between docs. This is an early warning that the workflow model is too broad.

**Recommendation — formalize only:**
1. Guest RSVP lifecycle
2. Vendor pipeline
3. Task lifecycle
4. Budget/payment lifecycle
5. Seating eligibility rules

Everything else: plain status fields, optional validations, not a generic state machine engine.

---

## 5. Side Effects / Event System — 🔴 Critical

An in-process dispatcher is acceptable for MVP only if used carefully.

**Failure modes:**
- Primary write succeeds, side effect 2 fails
- Duplicate side effects on retries
- Hidden coupling between modules
- Hard-to-debug cascades
- Circular updates

**Biggest design risk:** Side effects are used for things that should be **derived at read time** (meal counts, headcount, budget totals, selected vendors list). Persisting too many derived values creates multiple sources of truth.

**Recommendation:**
- **Invariants**: do inside the same transaction
- **Derived views**: compute on read
- **Non-critical async work**: outbox/event table later
- For MVP: no general event bus, just explicit service methods inside one transaction

---

## 6. Testability — 🟡 Important

Testable, but only if MCP stays thin.

**Good test strategy:**
- Unit tests: domain services / validators
- Integration tests: DB + transitions + authorization
- Contract tests: MCP tool schemas and responses
- Read-model tests: FastAPI aggregate endpoints
- Golden-path E2E: scripted ChatGPT flows with mocked tool calls

**Hard to test:**
- `get_next_actions()` scoring correctness
- Fuzzy matching (`update_guest(name_or_id, ...)`)
- Side-effect chains
- Prompt/tool-selection behavior across many similar tools

**Recommendation:** Treat MCP as an adapter. Do not put business logic directly inside tool handlers.

---

## 7. Scalability & Performance — 🟢 Nice-to-have

For the stated scale (200+ guests, 50+ vendors, 100+ tasks, 50+ concurrent weddings), this is fine.

**Watch-outs:**
- `get_wedding_context()` and overview pages can become N+1 query traps
- Polling many widgets separately is wasteful
- Large activity logs with snapshots can bloat reads

**Recommendation:** Build a small set of aggregated read endpoints. Polling is fine for MVP.

---

## 8. Extensibility — 🟡 Important

Extensible **if** the shared service layer is real.

**New modules:** Straightforward if each module is isolated in schema, service logic, and exposed via MCP + REST adapters.

**Different LLMs:** One of the strongest parts of the design. MCP gives portability if you don't rely on ChatGPT-specific prompt behavior.

**Mobile app:** This is where the design is weak — there's a read API but no non-LLM write API. If mobile is added later, you'll need REST/GraphQL write endpoints.

---

## 9. Operational Concerns — 🟡 Important

The audit log helps but is not enough by itself.

**If a user says "my guest list is wrong", you need:**
- Who changed it, when, through which tool
- What the input was
- What side effects ran
- Whether any failed

**Add to logs/audit:** request_id / correlation_id, tool name, actor user_id, wedding_id, success/failure, error details, tool args snapshot.

**Migrations:** Use Alembic, forward-only migrations, data backfills for enum/state changes, explicit playbook for workflow updates.

---

## 10. Security — 🔴 Critical

"MCP auth TBD" is the biggest unresolved issue in the whole design.

**Risks:**
- Cross-tenant data leakage
- One user operating on another wedding
- Fuzzy-match tools exposing other users' data
- Dashboard/API reading wrong wedding
- Destructive writes via ambiguous requests

**Required decisions before implementation:**
- How MCP user identity is established
- How active wedding is bound to that user
- How every tool/API checks authorization
- Whether viewers are strictly read-only

**Must-haves:** TLS in transit, managed Postgres encryption at rest, per-request authz checks, no trust in client-selected wedding without membership check, confirmations for destructive/high-impact actions.

---

## 11. Specific Red Flags

1. 🟢 ~~**Scope explosion**~~ → **RESOLVED.** MVP scoped to 6 core modules, ~45 MCP tools, 5 formalized workflows. See modules.md, mcp-server.md.
2. 🟢 ~~**Too much derived state**~~ → **RESOLVED.** RSVP counts, meal counts, budget totals, payment status all computed at read time. See schema.md "Derived vs Stored Data".
3. 🟢 ~~**Duplicate payment data**~~ → **RESOLVED.** `amount_paid` and `payment_status` removed from expense table. Derived from payment rows.
4. 🟢 ~~**Soft delete everywhere**~~ → **RESOLVED.** Soft deletes only on guest, vendor, task. All others hard-delete.
5. 🟡 **Inconsistent enums across docs** — Still a risk. Needs a single source of truth for all enum values before implementation.
6. 🟢 ~~**No final auth design**~~ → **RESOLVED.** OAuth 2.0 (Google), shared identity across ChatGPT and dashboard. See schema.md "Authentication & Authorization".
7. 🟡 **Undo is underspecified** — Audit log records deltas + correlation IDs. Full undo deferred to V2.
8. 🟢 ~~**Read-only dashboard vs future writable interactions**~~ → **RESOLVED.** Dashboard supports inline editing. Two-mode model documented. See ux-design.md.

---

## 12. What's Missing Before Coding

1. 🟢 ~~Authoritative **service-layer design**~~ → **RESOLVED.** Shared domain services documented in mcp-server.md.
2. 🟢 ~~**Auth/authz model**~~ → **RESOLVED.** OAuth 2.0 + wedding_member roles. See schema.md.
3. 🟢 ~~**Transaction/consistency model**~~ → **RESOLVED.** Three categories: derived on read, transactional side effects, future async. See ux-design.md "Smart Connections".
4. 🟢 ~~Which state machines are **real MVP workflows**~~ → **RESOLVED.** 5 formalized, rest are simple status enums. See workflows.md.
5. 🟡 **Migration/versioning strategy** — Alembic chosen (in README tech stack). Detailed playbook still needed before first schema change.
6. 🟡 **Destructive action policy** — Soft deletes on key entities. Confirmations for destructive actions. Full undo deferred to V2.
7. 🟢 ~~How much data is **derived vs persisted**~~ → **RESOLVED.** See schema.md "Derived vs Stored Data".
8. 🟢 ~~Whether future **non-LLM writes** are supported~~ → **RESOLVED.** Dashboard write endpoints documented. Shared service layer supports both.

---

## Top 5 Recommendations — Status

1. **🟢 ~~Cut MVP scope hard~~** → Done. 6 core modules, V2 modules tagged and deferred.
2. **🟢 ~~Reduce MCP tools to ~20–30~~** → Done. Tools tagged [MVP] vs [V2]. Summary tools consolidated. Templates reduced to 1 tool. Final MVP count is ~45 across 6 modules + templates (higher than original target but each module needs basic CRUD + summary tools).
3. **🟢 ~~Eliminate duplicated derived state~~** → Done. Computed on read, no stored aggregates.
4. **🟢 ~~Do not implement all 17 state machines~~** → Done. 5 formalized workflows, rest are simple status enums.
5. **🟢 ~~Lock down auth + authorization~~** → Done. OAuth 2.0 design with per-request authz checks documented.
