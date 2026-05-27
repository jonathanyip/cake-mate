# UX Review — From a Wedding Planner's Perspective

> Independent review conducted with a clean context window, role-playing as a stressed person planning their wedding for the first time.

---

## First Impressions

The three-question onboarding (names, date, budget) is good — much less intimidating than a 21-tab spreadsheet. But right after that, the immediate question is: **"okay… now what?"** If the primary interface is ChatGPT, users are being asked to trust a conversation as the main control panel for one of the biggest logistics projects of their life.

The dashboard overview sounds polished and useful as a snapshot — budget, guest count, checklist progress, vendor pipeline, deadlines, and recent activity in one place. That's grounding. But then learning it's read-only is where friction starts.

---

## Core Finding: Chat-First is Strong for Brainstorming, Weak for Maintenance

Chat is great for:
- Fuzzy input: "We toured this venue, it's gorgeous, fits 120, kinda expensive, can you log it?"
- Planning advice: "What should I do next?"
- Comparisons: "Help me compare these three photographers"

But wedding planning is not just fuzzy input. A lot of it is **boring admin** — tiny edits, fast corrections, bulk entry, repetitive cleanup.

---

## Scenario Walkthroughs

| Scenario | Experience |
|----------|-----------|
| **Mom texts 15 guest names with addresses** | This is where CakeMate loses to Google Sheets. In Sheets, you paste. In CakeMate, you have to trust parsing, structure, and confirmation. Feels slower and riskier. |
| **At a venue tour, logging impressions** | Chat could work for rambling naturally. But on a phone in bright sunlight with patchy reception, a dead-simple note form beats a conversation flow. |
| **Show caterer the dietary breakdown** | Actually sounds good. Summary/aggregate views are useful. But need a clean export to send immediately. |
| **Partner added guests, not sure which ones** | Activity feed helps here — "Allison added 3 guests." But once you spot a mistake, you want to fix it right there. |
| **Wedding date changes by 2 weeks** | Auto-recalculating tasks is genuinely valuable. But need a visible "here's what changed" review step, not silent automation. |
| **On phone at vendor meeting** | Reviewing vendor pipeline, editing costs, comparing quotes through conversation alone sounds clumsy. Need fast, tap-friendly controls. |

---

## Emotional Experience

The "next actions" idea could be very helpful **if** it truly reduces mental load. If it says, "Ignore the seating chart for now, your real priority is photographer + venue deposit," that feels like support.

But if it constantly surfaces overdue items, unbooked vendors, unanswered RSVPs, and missing fields, it could turn into a **beautifully designed source of guilt**. Wedding planning already comes with enough nagging energy from family, timelines, and social media. The product has to feel calming, not like another person asking why you haven't done enough.

---

## Trust in AI

**Partly trusted.** Trusted for summarizing, organizing, reminding, and maybe drafting. **Not** fully trusted as the only editing interface. Weddings are full of names, family politics, preferences, and details that are emotionally loaded. If the bot mis-parses one guest relationship, one plus-one, or one dietary restriction, that can cause real problems.

---

## What Would Send Me Back to Google Sheets

- No direct editing in the dashboard
- No bulk import / paste-friendly workflows, especially for guests
- No mobile-first quick capture for meetings and tours
- Exports/sharing not dead simple
- No clear distinction between advice mode and admin mode
- Weak collaboration flow for partners

---

## Top Concerns (Prioritized)

1. **🟢 ~~Read-only dashboard~~ → RESOLVED** — Dashboard now supports inline editing for quick fixes. Two-mode model: chat for creative work, dashboard for admin work. See ux-design.md "Two-Mode Interaction Model" and "Inline Editing Philosophy".

2. **🟢 ~~Chat overused as write interface~~ → RESOLVED** — Dashboard handles quick edits, status toggles, corrections. Chat reserved for brainstorming, advice, messy bulk input, comparisons. Clear separation documented.

3. **🟢 ~~Guest management feels fragile~~ → RESOLVED** — Dashboard now includes paste-from-clipboard support, CSV import with preview/confirmation step, and "Add Row" for single guests. Chat still available for natural-language adds.

4. **🟢 ~~Feature discovery~~ → RESOLVED** — "Explore more" section in sidebar shows inactive modules with descriptions. `get_next_actions()` surfaces module recommendations at the right time.

5. **🟢 ~~Mobile real-world use~~ → RESOLVED** — Mobile-first responsive design. Inline editing on mobile uses bottom-sheet modals. Complex views (seating, kanban) have list-based mobile fallbacks.

6. **🟢 ~~Action items could be emotionally draining~~ → RESOLVED** — Max 3 on overview, positive framing, snooze/dismiss controls, phase-appropriate filtering. Tone: encouraging, not urgent.

7. **🟡 Trust in AI parsing** — Partially addressed: dashboard inline editing gives users a direct control escape hatch. Every ChatGPT-driven change returns a structured confirmation. Could further improve with an "undo last action" feature (deferred to V2).

---

## Key Recommendation

**Allow lightweight inline edits on the dashboard for quick fixes.** Keep chat as the primary interface for complex/creative interactions (brainstorming, comparisons, advice, bulk messy input). But let users tap-to-edit a guest name, toggle an RSVP, or fix a phone number directly.

This creates two modes:
- **Chat mode** — creative, exploratory, advice-driven (ChatGPT)
- **Admin mode** — fast, precise, repetitive corrections (dashboard)
