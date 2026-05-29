# Open Questions

## Decided

- [x] **Auth model** — Multi-wedding support. A user (e.g., wedding planner) can manage multiple weddings. `wedding_member` table with roles: owner, partner, planner, viewer. Wedding selection via `set_active_wedding()` MCP tool.
- [x] **Multi-wedding support** — Yes. Core to the data model.
- [x] **Dashboard approach** — Two-mode interaction: visualization + inline editing for quick fixes. Complex/creative data entry via ChatGPT.
- [x] **Real-time updates** — Polling for MVP (SWR/React Query, poll on window focus + every 30s). WebSockets deferred to V2.
- [x] **Data import** — Dashboard supports paste-from-clipboard and CSV import for guest list. Full spreadsheet import deferred.
- [x] **MCP auth** — OAuth 2.0 (Google). ChatGPT uses OAuth authorization code flow to identify users. Dashboard uses NextAuth.js with the same Google OAuth provider. Both resolve to the same `user` record via `(auth_provider, auth_id)`. See schema.md "Authentication & Authorization".
- [x] **MVP scope** — 6 core modules (wedding settings, guests, budget, checklist, vendors, seating). Supporting modules deferred to V2. ~45 MCP tools for MVP. See modules.md.
- [x] **Derived vs stored state** — Budget totals, RSVP counts, meal counts, payment status are computed at read time, not persisted. Eliminates data drift. See schema.md "Derived vs Stored Data".
- [x] **State machines** — Only 5 formalized workflows for MVP (guest, vendor, task, budget/payment, seating). V2 modules use simple status enums. See workflows.md.

## Open (Non-Blocking)

- [ ] **Notifications** — Email/SMS reminders for upcoming tasks and payment due dates? *Recommendation: V2 feature. Use Celery beat + SendGrid/Twilio.*
- [ ] **Photo storage** — Where do mood board and gallery photos live? *Recommendation: Cloudinary for MVP (free tier, CDN, image transforms). S3 if self-hosting. V2 module — not needed for MVP.*
- [x] **Deployment** — Docker Compose with Nginx reverse proxy + Certbot auto-renewing SSL. Local dev via `deploy/docker-compose.dev.yml` or native processes with hot reload. All secrets in `.env`. See deployment.md.
- [ ] **Guest list CSV export** — Format? What columns? *Recommendation: Match vendor-expected formats (caterer needs name + meal + dietary, venue needs headcount).*
