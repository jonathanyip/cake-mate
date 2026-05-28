# User Experience Design

CakeMate's key differentiator over spreadsheet-based planning is a **guided, intelligent, conversational experience** paired with a **fast, editable dashboard** for day-to-day management.

---

## Two-Mode Interaction Model

CakeMate has two complementary interfaces, each optimized for different types of work:

| Mode | Interface | Best For | Examples |
|------|-----------|----------|----------|
| **Creative mode** | ChatGPT + MCP | Brainstorming, messy input, advice, comparisons, bulk natural-language entry | "Add my cousin Sarah and her husband", "Compare these 3 photographers", "What should I do next?" |
| **Admin mode** | Dashboard (inline editing) | Quick fixes, corrections, toggles, status updates, bulk table edits | Fix a typo in a guest name, toggle an RSVP, change a phone number, mark a task done |

**Why two modes?** Chat is great for fuzzy, exploratory, creative work. But wedding planning also involves a lot of repetitive admin — tiny edits, quick corrections, status toggles. Forcing every small change through a conversation creates unnecessary friction. The dashboard handles these "2-second fixes" directly.

**Implementation rule:** Both modes share the same domain service layer. MCP tools and FastAPI write endpoints call the same business logic — no duplicated validation or side effects.

---

## Core UX Principles

### 1. Guided Onboarding (Progressive Disclosure)

The spreadsheet dumps 21 tabs on you immediately. CakeMate starts simple and reveals modules as they become relevant.

**Initial setup — just 3 questions:**
1. Who's getting married? (names, sides)
2. When's the wedding? (date or approximate)
3. What's your budget? (total amount, currency)

**Progressive module activation:**
- Setting the date → Checklist auto-populates with due dates
- Adding first guest → Guest List module activates
- Adding first vendor → Vendor Pipeline + Budget Tracker activate
- Modules the user hasn't touched yet stay hidden, not empty

#### How to implement

- **Database:** Each module gets an `activated_at` timestamp column on a `wedding_modules` table (wedding_id, module_name, activated_at). NULL = not yet activated.
- **API:** `GET /api/wedding/{id}/modules` returns only activated modules. The dashboard renders only those.
- **MCP:** When the user's first action touches a module (e.g., `add_guest()`), the MCP server sets `activated_at` on that module and any dependent modules (adding a guest also activates the Seating Chart module in "preview" mode).
- **Dashboard:** Next.js uses the module list to conditionally render sidebar nav items. Inactive modules show as greyed-out "Coming soon" or are hidden entirely.
- **Onboarding flow:** A dedicated `setup_wedding(names, date, budget)` MCP tool handles initial creation. On the dashboard side, a step-by-step onboarding wizard (React multi-step form) collects the same 3 questions and calls the FastAPI endpoint.
- **Template seeding:** When the wedding date is set, a background job populates the `task` table with the 40 default checklist tasks, calculating due dates relative to the wedding date (e.g., "12 months before" = wedding_date - 365 days).

### 2. Conversational Data Entry

Nobody wants to fill out spreadsheet rows. ChatGPT + MCP makes natural language the primary input:

```
User: "Add my cousin Sarah and her husband to the guest list, they're on my side"
CakeMate: "Added Sarah + guest (2 people) on the bride's side. 
           Want to add their address for save-the-dates?"

User: "We visited The Ranch at Lake Sonoma yesterday, loved it. 
       It's $6,850 for 100+ guests"
CakeMate: "Added The Ranch at Lake Sonoma to your venue comparison:
           - Cost: $6,850
           - Capacity: 100+
           - Rating: not set yet
           Want to rate it or compare it with your other venues?"
```

#### How to implement

- **MCP tools with flexible parameters:** Tools like `add_guest()` accept partial data — only `name` and `side` are required, everything else (address, email, meal, dietary) is optional. The MCP server creates the record with what it has and returns what's missing so ChatGPT can follow up.
- **Batch operations:** A `add_guests_bulk(guests: list)` tool lets users add multiple guests in one message: *"Add Sarah, Mike, and the Johnsons — all on my side"* → ChatGPT calls the tool once with a list.
- **Confirmation responses:** Every write tool returns a structured confirmation that ChatGPT can present naturally. The response includes: what was created, what fields are still empty, and suggested next actions.
- **Fuzzy matching for updates:** `update_guest(name_or_id, fields)` supports matching by name (case-insensitive, partial match) so users don't need to know IDs. If ambiguous, the server returns candidates for ChatGPT to clarify: *"Did you mean Sarah Johnson or Sarah Lee?"*
- **No ChatGPT-side logic needed:** All parsing of natural language → structured data is handled by ChatGPT's native ability to call tools with typed parameters. We just need well-described tool schemas with clear parameter descriptions.

### 3. Proactive, Not Reactive

The spreadsheet waits for you to check it. CakeMate should surface what matters:

**Via `get_next_actions()` when the user opens a conversation:**
- "You're 6 months out and haven't booked a photographer — most good ones book 8-12 months ahead"
- "3 guests haven't RSVP'd and your caterer deadline is in 2 weeks"
- "Deposit for The Ranch is due next Friday ($3,425)"

**Future: push notifications via email/SMS:**
- Task due reminders
- Payment due alerts
- RSVP follow-up nudges

#### How to implement

- **`get_next_actions()` engine:** A Python service that runs priority scoring across all domains:
  ```python
  def get_next_actions(wedding_id: int) -> list[Action]:
      actions = []
      actions += check_overdue_tasks(wedding_id)        # tasks past due date
      actions += check_unbooked_vendors(wedding_id)      # vendor gaps vs timeline
      actions += check_pending_rsvps(wedding_id)         # invites sent but no RSVP
      actions += check_upcoming_payments(wedding_id)     # payments due within 14 days
      actions += check_budget_warnings(wedding_id)       # over-budget categories
      actions += check_unseated_guests(wedding_id)       # attending but no table
      return sorted(actions, key=lambda a: a.priority_score, reverse=True)
  ```
- **Priority scoring:** Each action gets a score based on: urgency (days until due), impact (budget amount, guest count), and phase appropriateness (don't nag about seating chart 12 months out). Score formula: `urgency_weight * days_factor + impact_weight * impact_factor`.
- **System prompt integration:** The ChatGPT system prompt instructs: *"When the user starts a conversation or asks 'what should I work on', call `get_next_actions()` first."* This makes proactive behavior automatic.
- **Dashboard alerts:** The same `get_next_actions()` engine powers an "Action Items" widget on the dashboard overview page via `GET /api/wedding/{id}/actions`.
- **Future notifications (email/SMS):** A scheduled job (cron or Celery beat) runs daily, calls `get_next_actions()` for each active wedding, and sends notifications for high-priority items via SendGrid (email) or Twilio (SMS). User notification preferences stored in a `notification_preferences` table.

### 4. One Thing at a Time (Reducing Decision Fatigue)

Weddings involve hundreds of micro-decisions. CakeMate should:

- Surface **one priority at a time** based on timeline phase and urgency
- Offer **templates** as starting points:
  - "Here's a typical ceremony timeline — want to start from this?"
  - "Most weddings in your budget range allocate ~30% to venue. You've budgeted 31% — right on track."
  - Default checklist tasks pre-populated from the 40-task template
- Frame checklists as **accomplishments**, not obligations:
  - "🎉 You've completed 60% of your planning — ahead of schedule!"

#### How to implement

- **Template system:** A `templates` directory in the codebase with JSON/YAML files for default data:
  - `checklist_template.json` — the 40 default tasks with relative due dates (e.g., `{"title": "Book venue", "phase": "10-11mo", "days_before_wedding": 330}`)
  - `budget_template.json` — default category allocations as percentages (e.g., Venue: 30%, Catering: 20%, Photo: 10%)
  - `ceremony_timeline_template.json` — a typical day-of schedule
  - `shotlist_template.json` — the default photography shotlist from the spreadsheet
- **Template application:** An `apply_template(wedding_id, template_name)` MCP tool that populates a module with template data. The user can accept the default and modify from there.
- **Budget benchmarking:** `get_budget_overview()` includes a `benchmark` field comparing the user's allocation percentages against the template. ChatGPT can present this: *"You've allocated 35% to venue — typical is 30%. That's fine, but you may want to trim somewhere else."*
- **Progress celebrations:** The dashboard shows progress rings and milestone badges. The MCP `get_planning_overview()` response includes a `milestones` array: `[{"name": "Guest List Started", "achieved": true}, {"name": "All Vendors Booked", "achieved": false}]`. ChatGPT can celebrate: *"🎉 You just hit 50% — halfway there!"*

---

## Dashboard Design

The dashboard serves two purposes: **visualization** (things spreadsheets are bad at) and **quick editing** (things chat is bad at). Complex data entry and planning advice happen via ChatGPT; the dashboard handles fast corrections, status toggles, and visual overviews.

### Inline Editing Philosophy

Not every field needs to be editable on the dashboard. The goal is to support "2-second fixes" — the kind of corrections that would be frustrating to do through a conversation.

**Editable on dashboard (admin mode):**
- Guest fields: name, side, count, contact info, RSVP status, meal choice, dietary restrictions
- Task status toggles: not started → in progress → done
- Vendor fields: name, cost, rating, contact info, notes, pipeline stage (via kanban drag)
- Budget fields: planned amounts, expense details, payment recording
- Seating: drag-and-drop guest-to-table assignment
- Any simple text/number/enum field

**Stay in ChatGPT (creative mode):**
- Adding guests from natural language ("add my cousin Sarah and her husband")
- Vendor comparisons and advice ("which photographer is the best value?")
- Planning guidance ("what should I do next?", "am I on budget?")
- Bulk messy input ("here are 15 guests my mom just texted me")
- Template application ("set up my default checklist")
- Cross-module questions ("how does booking this venue affect my budget?")

### Guest List: Paste & Import

The #1 UX pain point identified in review: entering large guest lists through chat is slow and error-prone.

**Solution: dashboard table with paste support**
- Spreadsheet-style table with "Add Row" button for single guests
- **Paste from clipboard**: user copies rows from a spreadsheet/notes → pastes into the table → CakeMate parses columns (name, address, email, phone) with a preview step before saving
- **CSV upload**: drag-and-drop CSV file → column mapping step → import
- Both methods show a **preview/confirmation step** before committing, so users can catch parsing errors

This does not replace the ChatGPT flow — users can still say "add Sarah and Mike, bride's side" for quick adds. But for 50+ guests with addresses, the dashboard table is faster.

### Module Discovery

Progressive disclosure is good for onboarding but risks hiding useful features forever. Solution: **Discover panel** on the sidebar.

- Active modules show normally in the sidebar
- Below the active modules, a collapsible "Explore more" section shows inactive modules with one-line descriptions and an "Activate" button
- `get_next_actions()` also surfaces module recommendations at the right time: *"You're 4 months out — have you thought about a photography shotlist?"*
- First-time activation shows a brief explainer: what this module tracks and how to use it

### Action Items: Supportive, Not Nagging

The action items widget is powerful but can feel like guilt if overused.

**Design guardrails:**
- Show **max 3 action items** on the overview page (user can click "see all" for the full list)
- Frame positively: "You're ahead of schedule on venue research! 🎉" alongside "Photographer booking is coming up"
- **Snooze/dismiss**: each action item has a "snooze 1 week" or "dismiss" option so users can deprioritize without guilt
- **Phase-appropriate**: don't surface seating chart reminders 12 months out — respect the timeline phases
- Tone: encouraging, not urgent. "When you're ready, you might want to..." not "⚠️ OVERDUE"

### Dashboard Page Inventory

#### 1. Overview Page (Home)

**User story:** "I want to see where my wedding planning stands at a glance."

**Layout:**
```
┌─────────────────────────────────────────────────────────┐
│  💍 Jonathan & Allison — Oct 18, 2027 (14 months away)  │
│  Phase: 10-11 Months Out  ·  Overall: 25% complete      │
├───────────────┬───────────────┬─────────────────────────┤
│  📊 Budget    │  👥 Guests    │  ✅ Checklist           │
│  $47,500      │  128 invited  │  ████░░░░░░ 25%         │
│  $23,840 left │  92 attending │  10 of 40 done          │
│  2 over-budget│  12 pending   │  3 overdue              │
├───────────────┴───────────────┴─────────────────────────┤
│  🔔 Action Items (from get_next_actions engine)         │
│  🔴 Book photographer (HIGH — most book 8-12mo ahead)   │
│  🔴 12 guests haven't RSVP'd (invites sent 3 weeks ago) │
│  🟡 Deposit due: The Ranch — $3,425 by Jun 15           │
│  🟢 Start building reception playlist                   │
├──────────────────────────┬──────────────────────────────┤
│  📈 Vendor Pipeline      │  📋 Recent Activity          │
│  ██ Booked: 3            │  • Allison added 3 guests    │
│  ░░ In Progress: 2       │  • DJ quote received ($1200) │
│  ░░ Not Started: 6       │  • Venue deposit paid ✓      │
│                          │  • Menu tasting scheduled     │
├──────────────────────────┼──────────────────────────────┤
│  🍽️ Meal Summary         │  📅 Upcoming Deadlines       │
│  Fish: 12                │  Jun 15 — Venue deposit      │
│  Chicken: 28             │  Jul 1 — Photographer book   │
│  Vegetarian: 8           │  Jul 15 — Save-the-dates out │
│  Pending: 44             │  Aug 1 — Caterer headcount   │
└──────────────────────────┴──────────────────────────────┘
```

**Data sources:** `GET /api/wedding/{id}/overview` (aggregated), `GET /api/wedding/{id}/actions`, `GET /api/wedding/{id}/activity`

**Key design decisions:**
- Action items show **max 3** on overview, framed positively, with snooze/dismiss controls
- Each action item has a "Chat about this" deeplink that opens ChatGPT with context
- Progress rings use color: green (on track), yellow (needs attention), red (behind)
- Activity feed shows the last 10 actions, human-readable (parsed from `wedding_activity` table)
- Summary cards (Budget, Guests, Checklist) are clickable — navigate to the detail page

#### 2. Budget Page

**User story:** "I want to understand where my money is going and if I'm on track."

**Components:**
- **Donut chart** — spending by category (planned vs actual overlay)
- **Category breakdown table** — each category as a row: planned, actual, paid, remaining, % of total
- **Over-budget alerts** — categories where actual > planned highlighted in red
- **Contribution tracker** — who pledged what, who's paid, remaining
- **Payment timeline** — upcoming payments as a sorted list with countdown badges
- **Budget benchmark** — your allocations vs typical wedding percentages (subtle bar comparison)

**Data sources:** `GET /api/wedding/{id}/budget`, `GET /api/wedding/{id}/contributions`, `GET /api/wedding/{id}/payments`

#### 3. Guest List Page

**User story:** "I want to see who's coming, who's not, and who still needs to respond — and quickly fix anything that's wrong."

**Components:**
- **RSVP gauge** — large visual: attending / declined / pending / not yet invited
- **Editable, filterable, sortable table** — columns: Name, Side, Count, RSVP, Meal, Dietary, Table, Invitation Status. All fields are **inline-editable** (click to edit, tab to next field).
- **Add Row / Paste / CSV Import** — three ways to add guests (see "Guest List: Paste & Import" above)
- **Side-by-side breakdown** — bride's side vs groom's side counts
- **Missing info indicators** — icons showing which guests are missing address, meal choice, etc.
- **Dietary summary panel** — aggregated dietary restrictions with counts (for caterer)
- **Export button** — download guest list as CSV for sharing with vendors (caterer format, venue format)

**Data sources:** `GET /api/wedding/{id}/guests`, `GET /api/wedding/{id}/guests/rsvp-summary`, `GET /api/wedding/{id}/guests/meal-summary`

#### 4. Vendor Pipeline Page

**User story:** "I want to see which vendors I'm researching, comparing, and have booked."

**Components:**
- **Kanban board** — columns: Researching → Contacted → Quoted → Booked (+ Rejected off to side)
- **Vendor cards** — name, category, cost, rating stars, days in stage, contact status
- **Category filter** — toggle to view one category at a time or all
- **Comparison view** — click a category to see side-by-side comparison table (cost, rating, pros/cons, capacity)
- **Booked vendors summary** — separate panel showing confirmed vendors with contract details

**Data sources:** `GET /api/wedding/{id}/vendors`, `GET /api/wedding/{id}/vendors?category=X`

**Note:** Kanban drag-and-drop is **functional** — dragging a vendor card between columns updates their pipeline stage via `PATCH /api/wedding/{id}/vendors/{vendor_id}`. Vendor card fields (cost, rating, contact) are also inline-editable.

#### 5. Timeline / Checklist Page

**User story:** "I want to see what I should be doing now and what's coming up."

**Components:**
- **Phase timeline** — horizontal bar showing all 8 phases, current phase highlighted
- **Task list by phase** — expandable sections, each task shows: title, due date, status, assigned to
- **Status filters** — toggle: all / not started / in progress / done / overdue
- **Progress per phase** — mini progress bars (3/8 done, 5/12 done, etc.)
- **Overdue section** — prominent callout for any past-due tasks

**Data sources:** `GET /api/wedding/{id}/tasks`, `GET /api/wedding/{id}/tasks?status=overdue`

#### 6. Seating Chart Page

**User story:** "I want to visualize table arrangements and see who's sitting where."

**Components:**
- **Visual table layout** — drag-and-drop canvas with tables as circles/rectangles, guest names inside
- **Table capacity indicators** — color-coded: green (seats available), yellow (almost full), red (at capacity)
- **Unseated guest sidebar** — list of attending guests not yet assigned, filterable by side
- **Table detail panel** — click a table to see: guest list, dietary mix, side balance, remaining seats
- **Stats bar** — total seated / total attending, tables at capacity, average table size

**Data sources:** `GET /api/wedding/{id}/seating`, `GET /api/wedding/{id}/guests?seated=false&rsvp=attending`

**Note:** Drag-and-drop seating assignment is **functional** — calls `PATCH /api/wedding/{id}/seating` to assign/move guests between tables. This is one of the strongest dashboard interactions.

#### 7. Day-Of Page [V2]

**User story:** "I want to see the wedding day schedule, music, and photo checklist."

**Components:**
- **Vertical timeline** — each event as a card with time, title, description, location, responsible vendor
- **Phase sections** — Getting Ready → Ceremony → Cocktail Hour → Reception → After Party
- **Linked data** — music cues shown inline with timeline events, photo shots tagged to moments
- **Photography shotlist tab** — checklist view with must-have flags, grouped by phase
- **Music playlist tab** — songs grouped by moment, with play links if available

**Data sources:** `GET /api/wedding/{id}/schedule`, `GET /api/wedding/{id}/music`, `GET /api/wedding/{id}/shotlist`

#### 8. Supporting Module Pages [V2] (Lighter Weight)

These pages are simpler list/table views:

| Page | View | Key Feature |
|------|------|-------------|
| **Wedding Party** | Table with photo/avatar placeholders | Attire status tracker (ordered → fitted → ready) |
| **Travel & Accommodation** | Card grid of hotels | Distance from venue, price range, booking links |
| **Registry** | Filterable table | Priority badges, purchase status, store links |
| **Gifts & Thank-Yous** | Two-panel: gifts received + thank-you status | Progress bar: X of Y thank-yous sent |
| **Packing List** | Categorized checklist | Pack progress %, grouped by bag/category |
| **Mood Board** | Pinterest-style grid | Image cards with category tags |
| **Food & Drinks** | Grouped by course | Cost per person, quantities from guest count |

### Implementation Notes

- **Design system:** [Terracotta](https://www.typeui.sh/design-skills/terracotta) — warm cream surfaces (`#F3E9D8`), ink-brown serif headlines (DM Serif Display), single terracotta accent (`#C56A3C`). See `docs/terracotta-design.md` for tokens and `docs/terracotta-skill.md` for AI coding instructions. All UI components must follow Terracotta guidelines.
- **Reference apps:** [Editorial example](https://terracotta-three.vercel.app/) (content/blog style) and [Product example](https://terracotta-pro.vercel.app/) (SaaS dashboard style — closer to CakeMate's use case). The product example demonstrates: CSS custom properties for theming (`--brand`, `--heading`, `--body`, `--border-default`, `--neutral-tertiary`), `rounded-[16px]` cards with subtle borders, `DM Sans` for UI body text alongside `DM Serif Display` for headlines, gradient primary buttons with glint effect, and stat cards with large serif numbers.
- **Tailwind CSS configuration:** Map Terracotta tokens to Tailwind custom theme — `colors.primary` = `#C56A3C`, `colors.secondary` = `#F3E9D8`, `colors.surface` = `#FFFFFF`, `colors.ink` = `#111827`, `colors.ink-brown` = `#3A241C`, `colors.ink-muted` = `#6F5A4E`. Use `fontFamily.serif` = `DM Serif Display`, `fontFamily.sans` = `DM Sans` (for UI text), `fontFamily.mono` = `JetBrains Mono`. Use CSS custom properties for dynamic theming.
- **Visual identity:** The dashboard should feel like a beautifully designed editorial magazine — warm, calm, readable. Not a dense enterprise dashboard. Cream canvas, white cards with `border border-[var(--border-default)] rounded-[16px]`, subtle shadows (`shadow-sm`), minimal visual noise. Terracotta accent used sparingly for primary actions, links, and selected states. Follow the SaaS reference app pattern for cards, stat blocks, and navigation.
- **Charting library:** [Recharts](https://recharts.org/) for budget donut/bar charts, progress rings, and gauge visualizations. Chart colors should use Terracotta tokens (primary for highlights, ink-muted for secondary data, semantic colors for status).
- **Kanban board:** [dnd-kit](https://dndkit.com/) (lightweight drag-and-drop for React) for vendor pipeline. Each column = pipeline stage, each card = vendor. Cards use white surface with subtle rule borders, not heavy shadows. Drag calls write endpoint.
- **Seating chart:** dnd-kit for drag-and-drop table layout. Tables as drop zones, guest cards as draggables. CSS Grid or canvas for freeform positioning.
- **Inline editing:** Use a lightweight inline-edit component pattern — click a cell to switch from display to input mode, save on blur/Enter, cancel on Escape. Optimistic updates with rollback on error. Input fields follow Terracotta form rules (18px text, 44px min height, terracotta focus ring).
- **Data fetching:** Next.js Server Components for initial page load. Client-side SWR or React Query for polling/refresh after updates (poll every 30s or on window focus). Mutations via SWR's `mutate()` for optimistic UI.
- **Responsive design:** Tailwind CSS, mobile-first. Overview works on phone (cards stack vertically). Complex views (seating, kanban) are desktop-optimized with mobile list fallback. On mobile, inline editing uses bottom-sheet modals instead of inline inputs.
- **Navigation:** Sidebar with module list (only activated modules shown). "Explore more" section for inactive modules. Wedding selector dropdown at top if user has multiple weddings. Navigation uses ink-brown text, terracotta for active state.
- **"Chat about this" links:** Action items and complex data sections include a deeplink/button to open ChatGPT with context.

### Wedding Selector

Users can manage multiple weddings. The dashboard header includes a **wedding selector** that is always visible:

- **Dropdown** in the top nav bar showing the current wedding name and date
- **Switch wedding:** Click to see all weddings the user has access to, grouped by role (owner/partner vs planner vs viewer)
- **Create wedding:** A "New Wedding" option at the bottom of the dropdown opens the onboarding wizard (3 questions: names, date, budget)
- **Empty state:** If the user has no weddings (first login), skip the dashboard and go straight to the onboarding wizard
- **Single wedding:** If the user has exactly one wedding, the selector is still visible (shows the wedding name) but doesn't need interaction

> **Note:** For MVP, only one person can edit a wedding at a time. Multi-editor collaboration (real-time conflict resolution, presence indicators) is deferred to V2.

### FastAPI Endpoints

#### Read Endpoints (GET)
```
GET /api/weddings                         → user's weddings
GET /api/wedding/{id}/overview            → aggregated stats
GET /api/wedding/{id}/actions             → prioritized action items
GET /api/wedding/{id}/activity            → recent activity feed
GET /api/wedding/{id}/modules             → activated modules

GET /api/wedding/{id}/budget              → category breakdown
GET /api/wedding/{id}/contributions       → contribution tracker
GET /api/wedding/{id}/payments            → upcoming payments

GET /api/wedding/{id}/guests              → filterable guest list
GET /api/wedding/{id}/guests/rsvp-summary → RSVP aggregation
GET /api/wedding/{id}/guests/meal-summary → meal/dietary aggregation
GET /api/wedding/{id}/guests/export       → CSV download

GET /api/wedding/{id}/vendors             → all vendors (filterable)
GET /api/wedding/{id}/vendors/compare     → side-by-side comparison

GET /api/wedding/{id}/tasks               → checklist (filterable)
GET /api/wedding/{id}/seating             → tables + assignments

# V2 Read Endpoints
GET /api/wedding/{id}/schedule            → day-of timeline
GET /api/wedding/{id}/music               → playlists by moment
GET /api/wedding/{id}/shotlist            → photography checklist
GET /api/wedding/{id}/party               → wedding party members
GET /api/wedding/{id}/accommodations      → hotel options
GET /api/wedding/{id}/registry            → registry items
GET /api/wedding/{id}/gifts               → gifts + thank-you status
GET /api/wedding/{id}/packing             → packing checklist
GET /api/wedding/{id}/inspo               → mood board items
GET /api/wedding/{id}/food                → menu items by course
```

#### Write Endpoints (for dashboard inline editing)
```
POST   /api/wedding/{id}/guests           → add guest(s) — supports single or batch
PATCH  /api/wedding/{id}/guests/{gid}     → update guest fields
DELETE /api/wedding/{id}/guests/{gid}     → remove guest
POST   /api/wedding/{id}/guests/import    → CSV/paste bulk import with preview

PATCH  /api/wedding/{id}/vendors/{vid}    → update vendor fields / pipeline stage
POST   /api/wedding/{id}/vendors          → add vendor

PATCH  /api/wedding/{id}/tasks/{tid}      → update task status/details
POST   /api/wedding/{id}/tasks            → add task

PATCH  /api/wedding/{id}/budget/{cid}     → update budget category
PATCH  /api/wedding/{id}/expenses/{eid}   → update expense
POST   /api/wedding/{id}/expenses         → add expense
POST   /api/wedding/{id}/payments         → record payment

POST   /api/wedding/{id}/seating/assign   → assign guest to table
DELETE /api/wedding/{id}/seating/{sid}     → remove seat assignment
POST   /api/wedding/{id}/tables           → add table
PATCH  /api/wedding/{id}/tables/{tid}     → update table

POST   /api/wedding/{id}/modules/{name}/activate → activate a module
PATCH  /api/wedding/{id}/actions/{aid}/snooze    → snooze an action item
PATCH  /api/wedding/{id}/actions/{aid}/dismiss   → dismiss an action item
```

> **Important:** Both MCP tools and FastAPI write endpoints call the same domain service layer. Business logic, validation, workflow enforcement, and side effects are never duplicated.

---

## Smart Connections (Automatic Cross-Module Updates)

These are things a spreadsheet can't do without manual effort:

| User Action | Automatic Effects |
| ----------- | ----------------- |
| Guest RSVPs "attending" | Seating slot needed (derived at read time), meal/headcount updates (derived at read time) |
| Guest RSVPs "declined" | Seating slot freed, counts updated (all derived at read time) |
| Vendor booked | Checklist task auto-completed, budget line item created **(transactional side effect)** |
| Wedding date set | All checklist tasks get auto-calculated due dates **(transactional side effect)** |
| Budget category over-spent | Warning surfaced via `get_next_actions()` **(derived at read time)** |
| All RSVPs received | "Final headcount to caterer" task auto-unlocked **(derived at read time)** |

#### How to implement

Per the technical review, side effects are categorized into three types:

1. **Derived at read time (no side effects needed):**
   - RSVP counts, meal counts, dietary tallies, unseated guest counts, budget totals, payment status
   - These are SQL aggregations computed when the dashboard or MCP tool reads data
   - This eliminates data drift entirely — there's no stored value that can get out of sync

2. **Transactional side effects (same DB transaction as the write):**
   - Vendor booked → create budget expense (if not exists)
   - Wedding date set → recalculate all task due dates
   - These happen inside the same database transaction as the primary write, so they either all succeed or all roll back
   - Implemented as explicit service method calls, not a generic event dispatcher

3. **Future: async side effects (V2):**
   - Notifications, email triggers, webhook calls
   - These would use an outbox pattern or task queue (Celery)

```python
# Domain service — NOT a generic event bus
class VendorService:
    def book_vendor(self, wedding_id: int, vendor_id: int, user_id: int):
        with db.transaction():
            vendor = self.repo.get(vendor_id, wedding_id)
            vendor.validate_can_book()  # must have quote
            vendor.pipeline_status = "booked"
            
            # Transactional side effect — same transaction
            if not self.expense_repo.exists_for_vendor(vendor_id):
                self.expense_service.create_from_vendor(vendor)
            
            self.activity_log.record(user_id, "vendor.booked", vendor)
```

- **No generic event dispatcher for MVP.** Explicit service calls are easier to debug, test, and reason about.
- **Idempotency:** Side effect methods check current state before acting (e.g., don't create a budget line item if one already exists for this vendor).
- **Application layer, not DB triggers:** All logic in Python for testability and visibility.

---

## Shared Planning Experience (Future — V2)

> ⏳ **Deferred to next iteration.** MVP focuses on single-user ChatGPT → Dashboard flow.

The spreadsheet is single-player. CakeMate can support collaboration:

- **Both partners** chat with the same CakeMate bot, seeing each other's updates
- **Task assignment**: "Can you handle the florist research?" → assigned to partner
- **Wedding planner view** with different permissions (can view all, edit assigned categories)
- **Family view** (read-only): parents can see budget contributions, guest list for their side

#### How to implement

- **User model:** A `user` table with OAuth auth. A `wedding_member` join table: `(user_id, wedding_id, role)` where role is `owner`, `partner`, `planner`, or `viewer`. See schema.md "Authentication & Authorization" for OAuth 2.0 design.
- **MCP auth:** Each ChatGPT MCP connection is associated with a user. The MCP server checks `wedding_member.role` before allowing writes. Viewers can only call `get_*` tools.
- **Activity feed:** A `wedding_activity` table logs every MCP write: `(wedding_id, user_id, action, details, timestamp)`. The dashboard shows a feed: *"Allison added 3 guests — 2 min ago"*. Partners see each other's changes in real-time.
- **Real-time updates (future):** WebSocket connection from the dashboard to the FastAPI backend. When an MCP tool writes to the DB, it publishes an event to a pub/sub channel (Redis or even Postgres LISTEN/NOTIFY). The dashboard subscribes and refreshes affected widgets.
- **Task assignment:** The `task` table already has an `assigned_to` field. MCP tool `assign_task(task_id, user_id)` sets it. The dashboard filters tasks by assignee. ChatGPT can say: *"I've assigned florist research to Jonathan."*

---

## Post-Wedding Features (Future — V2)

> ⏳ **Deferred to next iteration.** MVP ends at "Say I do."

The spreadsheet is abandoned after the wedding. CakeMate could:

- **Thank-you tracking** — who gave what, who's been thanked (already in state machine)
- **Wedding memory export** — timeline, vendor contacts, photos, music playlist as a keepsake
- **Vendor reviews** — rate vendors to help future CakeMate users
- **Archive** — everything preserved for reference

#### How to implement

- **Thank-you tracking:** Already modeled in the Guest Lifecycle state machine (→ Thank You Sent). The `get_thank_you_status()` MCP tool returns outstanding thank-yous. Dashboard shows progress: *"32 of 45 thank-you notes sent."*
- **Memory export:** A `GET /api/wedding/{id}/export` endpoint that generates a PDF or static HTML site with: timeline, vendor list, music playlist, photo gallery, guest list. Use a Python PDF library (WeasyPrint) or a static site generator.
- **Vendor reviews:** A `vendor_review` table: `(vendor_id, wedding_id, rating, review_text, created_at)`. Future feature: aggregate reviews across all CakeMate weddings to help new users choose vendors.
- **Archive mode:** A `wedding.status` field: `active` → `completed` → `archived`. Archived weddings are read-only. Data is retained but not counted against any active limits.
