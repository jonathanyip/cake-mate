# Workflows & State Machines

The reference spreadsheet uses a flat checklist — tasks grouped by time period with binary done/not-done status. CakeMate improves on this with **domain-specific workflows** that model the real planning process.

## Why State Machines?

The spreadsheet has several gaps:
1. **No dependency graph** — tasks are grouped by time, but there's no "can't do X until Y is done" logic
2. **No decision workflow** — comparison sheets exist but aren't connected to the checklist
3. **No budget-to-task linkage** — booking a vendor is both a checklist task AND a budget item, but disconnected
4. **No RSVP → downstream flow** — RSVPs should trigger meal count updates, seating needs, caterer headcount
5. **No collaborative assignments** — no tracking of who's responsible for what
6. **Binary status only** — no "in progress", "blocked", "waiting on vendor response"

## Design Principle: Formalized vs Simple Status

Not every domain needs a full state machine. Over-formalizing creates implementation burden and testing complexity.

- **Formalized workflows (MVP):** These have enforced transitions, validation rules, and cross-domain side effects. The server rejects invalid transitions.
- **Simple status fields (V2 modules):** These are just enum columns with no enforced transitions. The application tracks status but doesn't block invalid changes.

---

## Formalized Workflows (MVP — Server-Enforced)

These 5 workflows have validated transitions and cross-domain triggers.

### 1. Guest Lifecycle
```
Added → Save-the-Date Sent → Invitation Sent → RSVP: Attending → Meal Selected → Seated
                                                   ↓          ↓
                                              RSVP: Declined  RSVP: Not Sure (follow up)
                                                   ↓
                                                 Archived
```

> **Note:** "Thank You Sent" is a V2 extension to this lifecycle (see Post-Wedding Features in ux-design.md). MVP ends at "Seated".

**Enforced rules:**
- Can't send invitation before save-the-date
- Can't set meal choice before RSVP attending
- Can't assign seat before RSVP attending

**Cross-domain triggers (computed at read time, not persisted):**
- RSVP counts, meal counts, dietary tallies, unseated guest counts — all derived from current guest state via SQL aggregation
- "All guests RSVP'd" detection → unlocks "final headcount to caterer" task

### 2. Vendor Pipeline
```
Researching → Contacted → Quoted → Booked → Rejected (terminal)
```

**Enforced rules:**
- Can't book without a quote (estimated_cost must be set)
- Booking auto-creates a budget expense if one doesn't exist for this vendor

**Note:** The original design had finer states (Deposit Paid, Balance Paid). These are tracked on the linked `expense`/`payment` records instead — the vendor pipeline tracks the vendor relationship, not the payment flow.

### 3. Task Lifecycle
```
Not Started → In Progress → Done
                  ↓    ↑
              Skipped ──┘
```

**Enforced rules:**
- Can't mark done if dependencies (other tasks) are not yet done
- Due dates auto-calculated from wedding date and phase

**Note:** "Blocked" was removed — it adds complexity with little value. If a task can't proceed, it stays "Not Started" and the dependency system explains why.

### 4. Budget / Payment Lifecycle

Expenses and payments are separate entities. Payment status is **derived, not stored**.

```
Expense created → Payments recorded against it → Fully paid (when sum(payments) >= actual_cost)
```

**Enforced rules:**
- Payment amount can't exceed remaining balance on the expense
- `amount_paid` is always computed as `SUM(payments.amount) WHERE expense_id = X`
- `payment_status` is always derived: unpaid (no payments), partial (some), paid (full)
- Budget category totals are computed at read time via SQL aggregation

**Why derived?** The technical review identified that storing `amount_paid` and `payment_status` on the expense alongside a `payment` table creates duplicate state that will drift. Computing on read eliminates this entire class of bugs.

### 5. Seating Eligibility

Not a state machine per se, but a set of **validation rules**:
- Guest must have RSVP'd "attending" to be assigned a seat
- Table must have remaining capacity (assigned count < capacity)
- One seat per guest (enforced by unique constraint on `seat_assignment.guest_id`)

---

## Simple Status Fields (V2 Modules — Not Enforced)

These modules use plain enum columns. The application tracks status for display purposes but does not enforce transitions. This keeps V2 implementation lightweight.

| Module | Status Field | Values |
|--------|-------------|--------|
| Food & Drinks | `status` | brainstorming, tasting_scheduled, tasting_done, finalized |
| Music | — | No status needed; songs are just a list grouped by moment |
| Photography Shotlist | `captured` | boolean (true/false) |
| Wedding Party | `attire_status` | not_started, ordered, fitted, ready |
| Packing List | `packed` | boolean (true/false) |
| Registry | `purchased` | boolean (true/false) |
| Gifts | `thank_you_sent` | boolean (true/false) |
| Accommodation | — | No status needed; just a reference list |
| Mood Board | — | No status needed; just a collection of inspiration items |

> **Note:** Venue comparison and contributions are part of MVP modules (Vendor Management and Budget Tracker respectively) but use simple fields, not state machines. Venue comparison has no status field — vendors use the vendor pipeline workflow. Contributions track `pledged_amount` and `received_amount` directly.

---

## Master Planning Phases & Task Dependencies

The 8 timeline phases from the checklist, now with cross-module dependencies:

```
Phase 1: 12 Months Before
├── Set wedding vision/theme ──────────────► Mood Board starts
├── Set budget & contributions ────────────► Budget Tracker initialized
├── Draft guest list ──────────────────────► Guest List created
└── Hire wedding planner (optional) ───────► Vendor Pipeline: Planning

Phase 2: 10-11 Months Before
├── Choose wedding date ───────────────────► All task due dates auto-calculated
├── Book venue ────────────────────────────► Venue Comparison → Vendor Pipeline → Budget
├── Research key vendors ──────────────────► Vendor Pipeline starts (Photo, Catering, Entertainment)
├── Create wedding website & registry ─────► Registry module activated
└── Decide on wedding party ───────────────► Wedding Party module activated

Phase 3: 8-9 Months Before
├── Finalize guest list ───────────────────► Guest count locked for venue/catering
├── Order wedding dress/outfits ───────────► Vendor Pipeline: Attire & Beauty
├── Book florist, rentals ─────────────────► Vendor Pipeline: Flowers & Decoration
├── Send save-the-dates ───────────────────► Guest state: Added → STD Sent
└── Engagement photoshoot ─────────────────► Photography shotlist: Pre-Wedding

Phase 4: 6-7 Months Before
├── Book transportation & accommodation ───► Travel module, Vendor Pipeline: Transportation
├── Plan honeymoon ────────────────────────► Packing List: Honeymoon section
├── Schedule tastings ─────────────────────► Food & Drinks workflow starts
├── Finalize design/theme ─────────────────► Mood Board: Theme Finalized → share with vendors
└── Order wedding party attire ────────────► Wedding Party: Attire Ordered

Phase 5: 4-5 Months Before
├── Confirm vendor details ────────────────► All booked vendors confirmed
├── Book hair & makeup ───────────────────► Vendor Pipeline: Attire & Beauty
├── Start invitations ─────────────────────► Stationery vendor needed
├── Plan ceremony details ─────────────────► Day Schedule: Ceremony section
└── Marriage license research ─────────────► Checklist task (standalone)

Phase 6: 2-3 Months Before
├── Send invitations ──────────────────────► Guest state: STD Sent → Invitation Sent
├── Final dress fitting ───────────────────► Wedding Party: Attire Fitted
├── Create day-of schedule ────────────────► Day Schedule workflow starts
├── Buy wedding rings ────────────────────► Registry or standalone purchase
└── Write vows & speeches ────────────────► Checklist task (standalone)

Phase 7: 1 Month Before
├── Apply for marriage license ────────────► Packing List: add license
├── Final headcount to caterer ────────────► Requires: all RSVPs in → Food & Drinks: Quantities Set
├── Confirm vendor payments ───────────────► Budget: all deposits paid
├── Pack for honeymoon ───────────────────► Packing List: Honeymoon packed
└── Bachelor/bachelorette parties ─────────► Checklist task (standalone)

Phase 8: Wedding Day
├── Final venue walk-through ──────────────► Day Schedule: Finalized
├── Prepare emergency kit ─────────────────► Packing List: Emergency Kit packed
├── Hand off to coordinator ───────────────► Day Schedule + vendor contacts shared
└── Say "I do" 💕 ────────────────────────► All state machines: Complete!
```

---

## Cross-Domain Connections

State changes in one domain trigger awareness in others:

| Trigger                        | Downstream Effect                                       |
| ------------------------------ | ------------------------------------------------------- |
| Guest RSVPs "attending"        | Meal choice needed, seating chart slot needed, headcount updates |
| Guest RSVPs "declined"         | Free up seating, update headcount, adjust catering count |
| Vendor booked                  | Budget item created, checklist task auto-completed       |
| Vendor deposit paid            | Budget balance updated, payment tracked                  |
| All guests RSVP'd             | Trigger "final headcount to caterer" task                |
| Seating chart full             | Surface warning if attending count > available seats     |
| Wedding date set               | Auto-calculate all checklist task due dates              |
