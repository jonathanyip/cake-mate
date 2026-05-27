# MCP Server Design

## Shared Domain Service Layer

The MCP server and FastAPI both sit on top of a **shared domain service layer**. This is critical — business logic, validation, workflow enforcement, and side effects are implemented once and called by both adapters.

```
┌──────────────┐    ┌──────────────┐
│  MCP Tools   │    │  FastAPI     │
│  (ChatGPT)   │    │  (Dashboard) │
└──────┬───────┘    └──────┬───────┘
       │                   │
       └─────────┬─────────┘
                 ▼
       ┌──────────────────┐
       │  Domain Services │  ← single source of truth for all logic
       │  (guest_service,  │
       │   vendor_service, │
       │   budget_service) │
       └────────┬─────────┘
                ▼
       ┌──────────────────┐
       │   PostgreSQL     │
       └──────────────────┘
```

Each MCP tool is a thin adapter that calls a domain service method. Each FastAPI write endpoint calls the same method. This ensures:
- Validation rules are never duplicated
- Workflow enforcement (state machine transitions) applies regardless of entry point
- Side effects (cross-module updates) fire consistently
- Audit logging captures all changes from both interfaces

## Architecture: Prompt + Tools

The integration with ChatGPT uses **two layers**:

**System Prompt (lightweight)** — Sets personality and tone:
```
You are CakeMate, a friendly wedding planning assistant for {couple_name}'s 
wedding on {date}. You help plan every aspect of the wedding through 
conversation. Use the available tools to check planning status and make 
updates. Always check current status before suggesting next steps. 
Be warm, encouraging, and organized.

Key behaviors:
- At the start of a conversation, call get_wedding_context() to understand 
  where things stand, then greet the user with a brief status update.
- When the user asks "what should I do next?", call get_next_actions().
- When making changes, always confirm what you did and suggest a logical 
  next step.
- If a tool returns a validation error, explain it clearly and offer 
  alternatives.
- Never fabricate data — always call tools to check real state.
```

**MCP Tools (the real brains)** — Own all logic and state:

The prompt keeps the LLM's *personality*. The MCP server owns the *logic* and *state*. Clean separation — the LLM can never bypass workflow rules because the server enforces valid transitions.

**MCP Resources (context providers)** — Give ChatGPT rich background context without requiring explicit tool calls. These are read-only data sources the LLM can reference at any time.

---

## MCP Tool Categories

> Tools marked with **[MVP]** ship in v1. Others are designed but deferred to v2.

### Wedding Selection [MVP]
```
list_weddings()             → all weddings the user has access to (with role)
set_active_wedding(id)      → set which wedding subsequent tools operate on
create_wedding(names, date, budget, ...)  → create a new wedding
get_active_wedding()        → which wedding is currently selected
update_wedding(fields)      → update wedding settings: couple names, date, 
                              location, currency, theme/vision. Recalculates 
                              task due dates if wedding date changes.
```

> All tools below operate on the **active wedding**. If no wedding is selected, the server prompts the user to pick one. If the user only has one wedding, it's auto-selected.

### Context & Orientation [MVP]

These tools give ChatGPT enough context to be helpful without the user having to explain everything:

```
get_wedding_context()       → comprehensive snapshot: couple names, date, 
                              days until wedding, current phase, overall 
                              progress %, key stats (guest count, budget 
                              remaining, vendors booked), recent activity log.
                              ChatGPT should call this at conversation start.

get_planning_overview()     → high-level status across all domains:
                              per-module progress (e.g., "Guest List: 128 
                              invited, 92 attending, 12 pending"), which 
                              modules are activated, completion percentages.

get_next_actions()          → prioritized list of what to do next (see 
                              dedicated section below)

get_timeline_status()       → checklist progress by phase, showing which 
                              phase the couple is currently in based on 
                              wedding date, with completed/total per phase.
```

> **Note:** `get_planning_tips(topic)` was moved to an MCP Resource (see below) per technical review — it's static content, not a stateful tool.

### Guest Management [MVP]
```
get_guest_list(filters)     → list guests with optional filters:
                              side, rsvp_status, meal_choice, dietary,
                              has_address, invitation_status, table_assigned.
                              Returns: name, side, count, rsvp_status, 
                              meal_choice, dietary_restrictions, table, 
                              missing_fields[].
add_guest(name, side, count, ...)  → add a new guest. Only name and side 
                                     required. Returns created guest + 
                                     list of empty fields to follow up on.
add_guests_bulk(guests: list)      → batch add multiple guests at once.
update_guest(name_or_id, fields)   → update guest info. Supports fuzzy name 
                                     matching. Validates state transitions 
                                     (e.g., can't set meal without RSVP).
                                     Returns disambiguation list if ambiguous.
remove_guest(id)            → remove a guest (cascades: removes seat assignment)
get_guest_summary(type)     → aggregated guest data. type = "rsvp" (attending/
                              declined/pending counts), "meals" (meal choice 
                              counts + unselected), or "dietary" (restriction 
                              counts for caterer). Consolidates 3 tools into 1.
get_meal_options()          → available meal choices for this wedding (e.g., 
                              Fish, Chicken, Vegetarian). Per-wedding, not global.
set_meal_options(options)   → define/update what meal choices guests can pick 
                              from. Used during setup or when caterer menu changes.
get_dietary_options()       → available dietary restriction options for this 
                              wedding (e.g., Gluten-free, Nut allergy, Halal).
set_dietary_options(options) → define/update dietary restriction options.
```

### Budget & Payments [MVP]
```
get_budget_overview()       → per-category breakdown: planned, actual, paid,
                              balance. Includes total across all categories,
                              contribution total vs expenses, and benchmark 
                              comparison (% allocation vs typical wedding).
                              Flags over-budget categories.
add_expense(item, category, cost, vendor)  → add a budget line item
update_expense(id, fields)  → update expense details
record_payment(expense_id, amount, date)   → record a payment. Validates 
                              amount doesn't exceed balance.
get_payment_schedule()      → upcoming payments sorted by due date, with
                              days until due, vendor name, amount.
get_contributions()         → contributors with pledged vs received amounts
add_contribution(person, amount) → add or update a contribution
```

### Vendor Management [MVP]
```
get_vendor_pipeline(category)   → vendors in each stage for a category.
                                  Includes: name, stage, cost, rating, 
                                  days in current stage.
add_vendor(name, category, ...) → add a vendor to research. Optional: 
                                  website, location, contact, cost, rating,
                                  pros, cons.
update_vendor(id, fields)       → update vendor info, advance pipeline stage
book_vendor(vendor_id)          → book vendor. Validates: has quote? budget 
                                  ok? Auto-creates budget line item.
compare_vendors(category)       → side-by-side comparison table for all 
                                  vendors in a category: cost, rating, 
                                  capacity, location, pros/cons.
```

### Checklist & Tasks [MVP]
```
get_checklist(phase)        → tasks for a timeline phase with status
update_task(id, status)     → mark task status (validates transitions 
                              and dependencies)
add_task(title, phase, due_date, assigned_to)  → add custom task
get_upcoming_tasks(days)    → tasks due within N days, sorted by due date
get_overdue_tasks()         → all tasks past their due date
```

### Seating [MVP]
```
get_seating_chart()         → all tables with assigned guests, capacity,
                              remaining seats. Includes summary stats.
get_table_details(table_id) → specific table: who's seated, dietary mix,
                              remaining capacity
add_table(name, capacity)   → create a new table
update_table(id, name, capacity) → modify table details
assign_seat(guest_id, table_id)   → assign guest to table. Validates: 
                              guest RSVP'd attending, table has capacity.
remove_seat(guest_id)       → unassign guest from table
get_unseated_guests()       → guests who RSVP'd attending but aren't 
                              seated. Sorted by side for balanced seating.
suggest_seating(strategy)   → auto-suggest seating arrangement by strategy:
                              "by_side", "by_family", "mixed". Returns 
                              proposed assignments for user approval.
```

### Wedding Party [V2]
```
get_wedding_party()         → all members with roles, status, measurements
add_party_member(name, role, side, ...) → add a member
update_party_member(id, fields) → update info (measurements, attire status)
```

### Food & Drinks [V2]
```
get_menu(course)            → menu options for a course (appetizer, main, 
                              dessert, drinks) with costs and quantities
add_menu_item(course, name, description, cost, vendor) → add a dish
update_menu_item(id, fields) → update dish details
```

> **Note:** `get_meal_options()` and `set_meal_options()` moved to Guest Management [MVP] since guest meal selection depends on them.

### Music [V2]
```
get_music_playlist(moment)  → songs for a specific moment. If no moment 
                              specified, returns all songs grouped by moment.
add_song(title, artist, moment, link, notes) → add a song
remove_song(id)             → remove a song
reorder_songs(moment, song_ids) → set song order for a moment
```

### Day-Of Planning [V2]
```
get_day_schedule()          → full day timeline grouped by phase 
                              (pre-ceremony, ceremony, reception)
add_schedule_event(time, event, phase, notes) → add a schedule entry
update_schedule_event(id, time, notes)  → modify a schedule entry
remove_schedule_event(id)   → remove a schedule entry
get_shotlist(phase)         → photography shots for a phase with status
update_shot(id, fields)     → mark shot as captured, assign photographer
get_packing_list(category)  → packing items by category with packed status
add_packing_item(item, category, bag, quantity, responsible) → add item
update_packing_item(id, packed) → mark item as packed
```

### Travel & Accommodation [V2]
```
get_accommodations()        → hotel options with distance, price, amenities
add_accommodation(name, address, distance, price_range, ...) → add hotel
update_accommodation(id, fields) → update hotel details
```

### Registry & Gifts [V2]
```
get_registry(filters)       → registry items, filterable by category, 
                              priority, purchased status
add_registry_item(name, price, category, priority, store_link) → add item
update_registry_item(id, fields) → update item details
mark_gift_received(id, gifted_by, value) → record gift received, auto-links
                              to registry item if matched. Creates thank-you
                              tracking entry.
get_thank_you_status()      → who still needs a thank-you note, with gift 
                              details for personalization. Returns sent/total.
mark_thank_you_sent(gift_id) → mark thank-you as sent
```

### Templates [MVP]
```
apply_template(template_name) → populate a module with template defaults.
                              Returns what was created so ChatGPT can 
                              summarize: "I've added 40 checklist tasks 
                              based on your Oct 2027 date."
                              Supports: checklist, budget.
```

> **Simplified from 3 tools to 1.** `list_templates()` and `preview_template()` removed — template names are documented in the tool description, and ChatGPT can describe what a template contains before applying.

---

## MCP Resources (Context Providers) [MVP]

Resources are read-only data sources that ChatGPT can reference for background context. Unlike tools, they don't perform actions — they provide information to make the bot smarter.

```
resource://wedding/categories  → list of valid budget categories, vendor 
                                 categories, and timeline phases. Prevents 
                                 ChatGPT from inventing invalid categories.
                                 Note: meal options and dietary options are 
                                 per-wedding (use get_meal_options() and 
                                 get_dietary_options() tools instead).

resource://wedding/tips/{topic} → planning tips and best practices for a 
                                  topic. Pre-authored content that gives 
                                  ChatGPT domain expertise. Topics:
                                  budgeting, venue-search, guest-list,
                                  vendor-negotiation, timeline, seating.
```

> **Note:** `resource://wedding/summary` was removed — it duplicated `get_wedding_context()`. Resources should provide static/reference data; dynamic state belongs in tools.

---

## The `get_next_actions()` Tool

This is the key tool that makes CakeMate intelligent. The MCP server analyzes all domain state machines and surfaces prioritized, actionable recommendations:

```python
# Example response from get_next_actions()
[
    {
        "priority": "high",
        "domain": "vendors",
        "action": "No photographer booked — you're 8 months out",
        "detail": "Most photographers book 8-12 months ahead. You have 3 in your research pipeline.",
        "suggested_tool": "get_vendor_pipeline",
        "suggested_args": {"category": "Photo & Video"}
    },
    {
        "priority": "high",
        "domain": "guests",
        "action": "12 guests haven't RSVP'd — invitations sent 3 weeks ago",
        "detail": "Names: Sarah Johnson, Mike Chen, The Patels, ...",
        "suggested_tool": "get_guest_list",
        "suggested_args": {"rsvp_status": "pending", "invitation_status": "sent"}
    },
    {
        "priority": "medium",
        "domain": "budget",
        "action": "Deposit due for The Ranch at Lake Sonoma in 2 weeks",
        "detail": "$3,425 due by Jun 15. Current balance: $23,840.",
        "suggested_tool": "get_payment_schedule",
        "suggested_args": {}
    },
    {
        "priority": "low",
        "domain": "music",
        "action": "No reception playlist created yet",
        "detail": "You have ceremony music set but no reception songs.",
        "suggested_tool": "get_music_playlist",
        "suggested_args": {"moment": "reception"}
    }
]
```

ChatGPT then presents this conversationally:
> "You're 8 months out and don't have a photographer yet — that should be priority #1! Also, 12 guests haven't RSVP'd since you sent invitations 3 weeks ago. Want to start comparing photographers, or should we follow up on those RSVPs?"

---

## Workflow Enforcement

The MCP server **validates all transitions**. Examples:

| Action                  | Server Validates                                           |
| ----------------------- | ---------------------------------------------------------- |
| `book_vendor(id)`       | Vendor must have a quote. Budget category must have room.  |
| `assign_seat(g, t)`     | Guest must have RSVP'd "attending". Table must have capacity. |
| `update_task(id, done)` | Dependent tasks must be completed first.                   |
| `record_payment(id, $)` | Payment can't exceed remaining balance.                    |
| `update_guest(g, rsvp)` | Can't set meal choice before RSVP. Can't seat before RSVP. |
| `add_expense(category)` | Category must be a valid budget category.                  |

Invalid transitions return clear, actionable error messages:
```python
# Example error response
{
    "error": "cannot_book_vendor",
    "message": "Cannot book 'Golden Hour Photography' — no quote on file.",
    "suggestion": "Add a quote first with update_vendor(id, {cost: amount})",
    "current_state": "contacted"
}
```

ChatGPT relays this naturally:
> "I can't book that vendor yet — they haven't provided a quote. Want me to draft a message to request one?"

---

## Edge Cases & Pitfalls

### Conversation Context Loss
ChatGPT doesn't remember previous conversations. Mitigation:
- `get_wedding_context()` provides a full snapshot at conversation start
- The system prompt instructs ChatGPT to call it first
- MCP resources provide passive context that's always available

### Ambiguous User Input
User says "add John" — which John? To which wedding?
- Multi-wedding: `set_active_wedding()` must be called first (or auto-selected)
- Fuzzy matching returns candidates for disambiguation
- Every write tool returns confirmation so the user can catch mistakes

### Undo / Mistakes
User accidentally removes a guest or books the wrong vendor.
- `wedding_activity` log provides audit trail
- Soft deletes: `deleted_at` timestamp instead of hard delete
- Future: `undo_last_action()` tool that reverses the most recent write

### Large Guest Lists
100+ guests with meal choices, dietary restrictions, seating assignments.
- `get_guest_list()` supports pagination and filtering — ChatGPT won't try to dump 200 guests at once
- `get_guest_summary(type)` provides aggregated views (RSVP counts, meal counts, dietary counts)
- `get_unseated_guests()` returns only actionable items

### Budget Drift
User adds expenses but doesn't update the budget, or forgets to record payments.
- `get_budget_overview()` always shows actual vs planned, highlighting drift
- `get_next_actions()` flags over-budget categories and upcoming payments
- Budget benchmark comparison shows if allocations are unusual
