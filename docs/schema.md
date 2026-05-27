# Database Schema

> Detailed schema with SQL DDL will be defined when we move to implementation.

## Authentication & Authorization

CakeMate uses **OAuth 2.0** as the single auth mechanism across both interfaces.

### Auth Flow

```
┌──────────────┐     OAuth 2.0      ┌──────────────┐
│   ChatGPT    │───────────────────►│  CakeMate    │
│   (MCP)      │  Authorization     │  Auth Server │
└──────────────┘  Code Flow         └──────┬───────┘
                                           │
┌──────────────┐     OAuth 2.0      ┌──────┴───────┐
│   Dashboard  │───────────────────►│  User DB     │
│   (Next.js)  │  (same provider)   └──────────────┘
└──────────────┘
```

**How it works:**

1. **ChatGPT → MCP:** ChatGPT's MCP integration supports OAuth. When a user connects CakeMate in ChatGPT, they go through an OAuth authorization code flow. ChatGPT stores the access token and passes it with every MCP tool call. The MCP server validates the token to identify the user.

2. **Dashboard → FastAPI:** The Next.js dashboard uses the same OAuth provider via NextAuth.js. The user logs in once, gets a session, and all API calls include the auth token.

3. **Same user identity:** Both interfaces resolve to the same `user` record via `(auth_provider, auth_id)`. A user who connects via ChatGPT and logs into the dashboard sees the same weddings and data.

### OAuth Provider

For MVP, support **Google OAuth** (most wedding planners already have Google accounts). The design supports adding more providers later.

- `auth_provider` — e.g., "google", "github" (future)
- `auth_id` — the provider's unique user ID (e.g., Google sub claim)
- On first OAuth login, a `user` record is auto-created (just-in-time provisioning)

### Authorization Model

Every request (MCP tool call or API request) is authorized:

1. **Extract user** from OAuth token → look up `user` by `(auth_provider, auth_id)`
2. **Check wedding access** → query `wedding_member` for `(user_id, wedding_id)`
3. **Check role permissions:**

| Role | Read | Write (CRUD) | Manage Members | Delete Wedding |
|------|------|-------------|----------------|----------------|
| **owner** | ✅ | ✅ | ✅ | ✅ |
| **partner** | ✅ | ✅ | ✅ | ❌ |
| **planner** | ✅ | ✅ | ❌ | ❌ |
| **viewer** | ✅ | ❌ | ❌ | ❌ |

4. **Scope enforcement:** Every domain service method takes `user_id` and `wedding_id` as parameters and verifies membership before any read or write. This is not optional — it's a hard requirement on the service layer.

### Security Rules

- **No cross-tenant leakage:** All queries are scoped to `wedding_id`. Fuzzy guest matching only searches within the active wedding.
- **Active wedding binding:** `set_active_wedding()` verifies the user is a member before allowing selection.
- **Token validation:** MCP server validates OAuth access tokens on every request. Expired tokens return 401.
- **TLS required:** All API and MCP communication over HTTPS.
- **No secrets in DB:** OAuth tokens are not stored — they're validated per-request. Only `auth_provider` + `auth_id` are persisted.

---

## Multi-Wedding & User Model

A single user (e.g., a wedding planner) can manage multiple weddings. Every data entity is scoped to a specific wedding.

- `user` — id, name, email, avatar_url, auth_provider, auth_id, created_at
- `wedding` — id, couple_name_1, couple_name_2, couple_side_1 (e.g., "bride"), couple_side_2 (e.g., "groom"), date, location, currency, timezone, status (planning/completed/archived), created_at
- `wedding_member` — user_id, wedding_id, role (owner/partner/planner/viewer), created_at

A user selects which wedding they're working on via the MCP `set_active_wedding(wedding_id)` tool or by referencing it in conversation (*"Let's work on the Smith wedding"*). All subsequent tool calls are scoped to that wedding.

## Module Activation

Modules are revealed progressively as the user engages with them (see UX Design → Progressive Disclosure).

- `wedding_module` — wedding_id, module_name, activated_at (NULL = not yet activated), display_order

## Core Entities

> All entities below have a `wedding_id` foreign key and `created_at`, `updated_at` timestamps (omitted for brevity).

### Soft Deletes

Only entities where accidental deletion would be painful use soft deletes (`deleted_at` timestamp):
- `guest` — removing a guest by accident loses RSVP, meal, seating data
- `vendor` — removing a vendor loses pipeline history and quotes
- `task` — removing a task loses completion status and dependencies

All other entities use **hard deletes**. This keeps queries simple — no `WHERE deleted_at IS NULL` on most tables.

### Derived vs Stored Data

To avoid data drift (per technical review), these values are **computed at read time**, not stored:
- `expense.amount_paid` → `SELECT SUM(amount) FROM payment WHERE expense_id = X`
- `expense.payment_status` → derived from amount_paid vs actual_cost
- Budget category totals → `SELECT SUM(actual_cost) FROM expense WHERE category_id = X`
- RSVP counts → `SELECT COUNT(*) FROM guest WHERE rsvp_status = 'attending' AND wedding_id = X`
- Meal counts → `SELECT meal_choice_id, COUNT(*) FROM guest WHERE rsvp_status = 'attending' GROUP BY meal_choice_id`
- Unseated guest count → attending guests minus seated guests

This eliminates an entire class of bugs where side effects fail to update derived values.

### Guest List

- `guest` — id, name, side, head_count (default 1), email, phone, address, invitation_status (not_sent/save_the_date_sent/invited), rsvp_status (pending/attending/declined/not_sure), meal_choice_id (FK → meal_option), notes, extra (JSONB for custom fields like shuttle_needed, song_request)
- `guest_dietary_restriction` — guest_id, restriction (FK → dietary_option or freetext)
- `meal_option` — id, wedding_id, name (e.g., "Fish", "Chicken", "Vegetarian"), description, cost_per_person
- `dietary_option` — id, wedding_id, name (e.g., "Gluten-free", "Nut allergy", "Halal", "Vegan")

> Meal options and dietary options are defined per-wedding so couples can customize their choices.

### Budget & Payments

- `budget_category` — id, name (Venue & Rentals, Catering & Bar, etc.), planned_amount, display_order
- `expense` — id, item_name, category_id, estimated_cost, actual_cost, due_date, vendor_id (optional FK), notes
- `payment` — id, expense_id, amount, date, method, notes
- `contribution` — id, person_name, relationship, pledged_amount, received_amount, notes

> Payments are a separate table from expenses to support multiple partial payments per expense (e.g., deposit + final payment).

### Vendors

- `vendor` — id, name, category, pipeline_status (researching/contacted/quoted/booked/rejected), estimated_cost, actual_cost, rating (1-5), website, contact_name, contact_email, contact_phone, location, capacity, pros (text), cons (text), notes, extra (JSONB)
- `venue_comparison` — id, vendor_id (FK), ceremony_fee, reception_fee, per_person_cost, min_guests, max_guests, distance_from_city, parking, accommodation_on_site, outdoor_option, indoor_option, catering_included, alcohol_included

> Venue comparison extends the vendor table with venue-specific fields. Other vendor categories use the generic vendor fields + JSONB extra.

### Checklist & Tasks

- `task` — id, title, description, phase (12mo/10-11mo/8-9mo/6-7mo/4-5mo/2-3mo/1mo/wedding-day), due_date, status (not_started/in_progress/done/skipped), assigned_to (FK → wedding_member), category, is_template_task (boolean), sort_order
- `task_dependency` — task_id, depends_on_task_id

### Seating

- `seating_table` — id, name (e.g., "Table 1", "Head Table"), capacity, table_type (round/rectangular/custom), position_x, position_y (for visual layout)
- `seat_assignment` — id, guest_id, table_id

### Day-Of Planning

- `schedule_event` — id, time, end_time, title, description, phase (getting_ready/pre_ceremony/ceremony/cocktail_hour/reception/after_party), location, vendor_id (optional — which vendor is responsible), sort_order
- `song` — id, title, artist, moment (processional/recessional/first_dance/parent_dance/cake_cutting/bouquet_toss/last_dance/dinner/party/ceremony), link, notes, sort_order
- `photo_shot` — id, description, phase (getting_ready/ceremony/family_portraits/couple_portraits/reception), location, people_included, is_must_have (boolean), captured (boolean), photographer_notes, sort_order

### Wedding Party

- `wedding_party_member` — id, name, role (best_man/maid_of_honor/groomsman/bridesmaid/flower_girl/ring_bearer/officiant/usher/other), side, email, phone, attire_status (not_started/ordered/fitted/ready), measurements (JSONB), responsibilities (text), notes

### Supporting Modules

- `packing_item` — id, item_name, category (ceremony/reception/honeymoon/toiletries/documents/emergency_kit), bag, quantity, responsible (FK → wedding_member or name), packed (boolean)
- `registry_item` — id, name, price, category, priority (must_have/nice_to_have/luxury), purchased (boolean), purchased_by, store_name, store_link, notes
- `gift` — id, registry_item_id (optional FK), item_description, estimated_value, gifted_by, received_date, thank_you_sent (boolean), thank_you_sent_date, notes
- `accommodation` — id, hotel_name, address, distance_from_venue, price_per_night_low, price_per_night_high, amenities (JSONB), booking_link, block_code, block_deadline, notes
- `inspo_item` — id, category (color_palette/bride_attire/groom_attire/decor/flowers/cake/invitation/other), title, description, image_url, source_url, notes
- `food_item` — id, course (appetizer/main/dessert/drink/late_night), name, description, cost_per_person, vendor_id (optional FK), quantity, notes

### Activity & Audit

- `wedding_activity` — id, wedding_id, user_id, action (e.g., "guest.added", "vendor.booked"), entity_type, entity_id, changes (JSONB — delta only, e.g., `{"rsvp_status": {"from": "pending", "to": "attending"}}`), correlation_id (groups related changes from one user action), created_at

> The activity log powers the dashboard activity feed and enables future undo functionality. Every domain service write logs an entry. Uses **deltas** (not full before/after snapshots) to keep storage lean and queries fast.

## Key Relationships

```
user 1──* wedding_member *──1 wedding
wedding 1──* wedding_module
wedding 1──* guest
wedding 1──* meal_option
wedding 1──* dietary_option
guest *──1 meal_option
guest 1──* guest_dietary_restriction
wedding 1──* budget_category 1──* expense
expense 1──* payment
wedding 1──* contribution
wedding 1──* vendor
vendor 1──? venue_comparison
wedding 1──* task
task *──* task (via task_dependency)
wedding 1──* seating_table 1──* seat_assignment *──1 guest
wedding 1──* schedule_event
schedule_event *──? vendor
wedding 1──* song
wedding 1──* photo_shot
wedding 1──* wedding_party_member
wedding 1──* packing_item
wedding 1──* registry_item
wedding 1──* gift
gift *──? registry_item
wedding 1──* accommodation
wedding 1──* inspo_item
wedding 1──* food_item
food_item *──? vendor
wedding 1──* wedding_activity
expense *──? vendor
```

## Indexes (Key Queries)

These are the most frequent queries; indexes should be added for performance:

| Table | Index | Purpose |
|-------|-------|---------|
| `guest` | `(wedding_id, rsvp_status)` | Filter guests by RSVP status |
| `guest` | `(wedding_id, side)` | Filter guests by side |
| `expense` | `(wedding_id, category_id)` | Budget breakdown by category |
| `expense` | `(wedding_id, due_date)` | Upcoming payment schedule |
| `vendor` | `(wedding_id, category, pipeline_status)` | Vendor pipeline view |
| `task` | `(wedding_id, phase, status)` | Checklist by phase |
| `task` | `(wedding_id, due_date)` | Upcoming/overdue tasks |
| `wedding_activity` | `(wedding_id, created_at)` | Recent activity feed |
| `seat_assignment` | `(table_id)` | Table occupancy check |
| `seat_assignment` | `(guest_id)` UNIQUE | One seat per guest |
