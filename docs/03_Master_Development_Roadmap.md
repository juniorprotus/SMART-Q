# SMART-Q — Master Development Roadmap

## 1. Purpose

This roadmap documents the development phases of SMART-Q, distinguishing **verified completed work** (evidence from repository source code and test results) from **planned work** (requirements from the Product Requirements Document that are not yet implemented). No historical completion details are invented where evidence is unavailable.

## 2. Completed phases (verified)

### Phase 4.2 — Authentication and core queue lifecycle

| Sub-step | Description | Evidence |
|----------|-------------|----------|
| 4.2.1 | Service management audit | Read-only audit of `GET /api/services`, service models, seeding; no service CRUD existed yet |
| 4.2.3 | Backend admin service endpoints | `POST/PATCH/PATCH-status /api/admin/services` implemented; tests passing |
| 4.2.4 | Frontend service-management UI | `ServicesView.tsx` with create/edit/activate/deactivate implemented |
| 4.2.5 | E2E verification | 27/27 API checks, 211 backend tests passing, frontend build clean |
| 4.2.6 | Login 401 root-cause investigation (read-only) | Identified CWD-relative `sqlite:///./smartq.db` causing server to open empty root `smartq.db` (0 users) instead of `backend/smartq.db` (7 users) |
| 4.2.7 | Database-path correction | `backend/app/database.py` changed to absolute app-relative path `backend/smartq.db`; regression test added; 214 backend tests passing |

### Phase 4.3 — Workflow verification and UI corrections

| Sub-step | Description | Evidence |
|----------|-------------|----------|
| 4.3.1 | Full-system architecture and integration audit | Read-only audit covering all roles, workflows, contracts, data lifecycle, test coverage, roadmap readiness |
| 4.3.2 | Student workflow audit | Read-only verification of ticket lifecycle scenarios; identified duplicate-ticket and server-side-recovery gaps |
| 4.3.2.1 | Student workflow corrections | Backend duplicate-active-ticket prevention (409); frontend `fetchMyTickets` integration; multi-ticket dashboard UI; 6 regression tests added; 220 backend tests passing |
| 4.3.2.2 | Student dashboard UI and responsive design | Fixed blinking "Restoring tickets..." button (removed dependency loop in recovery `useEffect`); CSS redesign for ticket cards, service cards, loading/empty states, responsive breakpoints |
| 4.3.2.3 | Student dashboard layout refinement | Fixed ticket number/badge overlap; vertical ticket-card layout; full-width action buttons; vertical queue-panel section stacking; responsive overrides |
| 4.3.2.4 | Join Virtual Queue button position | Reduced `.queue-panel` margin-top from 24px to 12px; removed duplicate CSS rule |
| 4.3.2.5 | QUEUE REQUEST section layout | Moved join button below heading and above stat cards; stats-grid in one row on desktop; mobile stacking |
| 4.3.2.6 | Waiting/Recent tickets horizontal layout | `repeat(2, minmax(0, 1fr))` for `.active-tickets-list` and `.ticket-history-list` on desktop/laptop; single-column on mobile |
| 4.3.3 | Staff workflow verification | Read-only audit of staff dashboard, queue operations, concurrency safeguards; all 12 scenarios PASS at source level |
| 4.3.4 | Administrator workflow verification | Read-only audit of admin staff/service/assignment management, audit logging, safeguards; all 11 scenarios PASS at source level |

### Verification summary

- Backend test suite: **220 tests passing**
- Frontend TypeScript: **Pass**
- Frontend ESLint: **Pass** (0 errors)
- Frontend production build: **Pass**
- Login confirmed working for all three roles (Step 4.2.7)

## 3. Remaining phases (planned)

### Phase 4.3.5 — Establish project documentation (complete)

| Activity | Description | Status |
|----------|-------------|--------|
| Create `docs/01_Project_Concept_Note.md` | Problem statement, solution, objectives, users, innovation, impact, scope, future expansion | Complete |
| Create `docs/02_Product_Requirements_Document.md` | Functional and non-functional requirements, roles, AI/notification/prediction requirements, acceptance criteria | Complete |
| Create `docs/03_Master_Development_Roadmap.md` | Completed vs planned phases, milestones, dependencies, completion criteria | Complete |
| Create `docs/04_Outstanding_Issues_Register.md` | All known issues with status, priority, impact, required review | Complete |

### Phase 4.4 — System hardening and verification (partially complete)

| Activity | Description | Dependencies | Completion criteria | Status |
|----------|-------------|--------------|---------------------|--------|
| Token revocation/logout endpoint | Server-side JWT revocation with jti + token blocklist table | Step 4.3.5 docs | Endpoint returns 204; revoked tokens rejected | Open (ISSUE-003) |
| `QueueTicket.user_id` NOT NULL constraint | Database migration to enforce ticket ownership | Step 4.3.5 docs | Migration applies cleanly; existing data valid | Deferred (ISSUE-004) |
| Ticket lifecycle audit logging | Log create/call-next/complete/cancel to `AuditLog` | Step 4.3.5 docs | Audit records created for ticket transitions | Complete (ISSUE-005) |
| Rate limiting on auth endpoints | Protect login/register from brute force | Step 4.3.5 docs | Login/register rate-limited | Implemented and tested |
| Staff assignment refresh | Periodic refresh of assigned services in staff dashboard | Step 4.3.4 | Newly assigned services appear without re-login | Resolved (ISSUE-002) |

**Rate limiting implementation notes (Phase 4.4):**
- Login: 10 requests per IP per 15 minutes; 5 requests per normalized email per 15 minutes.
- Registration: 5 requests per IP per 15 minutes.
- HTTP 429 with `Retry-After` header.
- Thread-safe in-memory sliding-window; no new dependencies; no database migrations.
- No JWT, password-hashing, or session-management changes.
- Verification: 259 backend tests passed (22 auth tests, 12 new rate-limiting tests). Normal login and registration tested successfully. Live HTTP 429 observed in browser Network panel. Exact per-email and per-IP threshold behaviour was not independently confirmed. No claim of complete live threshold verification.

### Phase 4.5 — AI model selection and knowledge base (partially complete)

| Activity | Description | Dependencies | Completion criteria | Status |
|----------|-------------|--------------|---------------------|--------|
| Evaluate free/open-source AI models | Select suitable model for conversational assistant | Phase 4.4 | Model selected and documented | Complete (Phase 4.5.2) |
| University-verified knowledge base | Create service/FAQ knowledge base for University of Eldoret | Phase 4.5 model selection | Knowledge base populated and queryable | Blocked (prerequisites unsatisfied) |

### Phase 4.5.2 — AI model evaluation (complete)

| Activity | Description | Evidence |
|----------|-------------|----------|
| Benchmark Llama 3.2 3B | 40 scenarios × 3 reps = 120 calls; automated + manual reconciliation (92 assessments) | `C:\SMART-Q-Benchmark\PHASE_4_5_2_LLAMA_GROUNDED_EVALUATION.md` |
| Benchmark Mistral 7B | 40 scenarios × 3 reps = 120 calls; automated + manual reconciliation (153 assessments) | `C:\SMART-Q-Benchmark\PHASE_4_5_2_MISTRAL_GROUNDED_EVALUATION.md` |
| Benchmark Phi 3.5 | 40 scenarios × 3 reps = 120 calls; automated only (2 execution errors) | `C:\SMART-Q-Benchmark\grounded_phi35_results.csv` |
| Comparative evaluation | Consolidated comparison of all three models | `C:\SMART-Q-Benchmark\PHASE_4_5_2_FINAL_MODEL_COMPARATIVE_EVALUATION.md` |

**Candidate recommendation:** Llama 3.2 3B (preferred), Mistral 7B (alternative), Phi 3.5 (not recommended).

**Production AI integration:** Not approved. Requires application-level data scoping, authorization enforcement, output validation, audit logging, rate limiting, and integration testing before any model is deployed.

### Phase 4.5.1 — University-verified knowledge base (blocked)

| Activity | Description | Dependencies | Completion criteria | Status |
|----------|-------------|--------------|---------------------|--------|
| Create service/FAQ knowledge base | Populate and query university service information | Phase 4.4 complete | Knowledge base populated and queryable | Blocked (Phase 4.4 incomplete) |

### Phase 4.6 — Conversational AI integration (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| AI assistant in student dashboard | Chat interface for service discovery and guidance | Phase 4.5 | Assistant responds to student queries |
| AI-assisted service discovery | Recommend services based on student need | Phase 4.5 | Relevant service suggestions returned |

### Phase 4.7 — Student notifications (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| Ticket status notifications | Notify on waiting→serving→completed/cancelled | Phase 4.4 | Notifications delivered on status change |
| Queue advancement notifications | Notify as student approaches front of queue | Phase 4.4 | Timely advancement alerts |

### Phase 4.8 — Queue prediction and analytics (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| Store `completed_at` on tickets | Add timestamp column to `QueueTicket` | Phase 4.4 | Column present; populated on completion |
| Wait-time prediction | Predict wait from historical completion data | Phase 4.8 data | Prediction displayed to students |
| Demand forecasting | Forecast service demand for capacity planning | Phase 4.8 data | Forecasting dashboard for administrators |

### Phase 4.9 — WebSocket real-time updates (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| Replace 5-second polling with WebSocket | Live ticket status updates | Phase 4.4 | Sub-second status propagation |

### Phase 4.10 — Multi-university support (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| Super administrator role | Cross-university oversight | Phase 4.4 | Super admin can manage multiple universities |
| Tenant scoping (`university_id`) | Data isolation per university | Phase 4.4 | Queries scoped by university |
| Multi-tenant deployment | Deploy for multiple universities | Phase 4.10 tenant scoping | Successful pilot at second university |

### Phase 4.11 — Pilot preparation and innovation challenge presentation (planned)

| Activity | Description | Dependencies | Completion criteria |
|----------|-------------|--------------|---------------------|
| University of Eldoret pilot | Initial deployment at target institution | Phases 4.4–4.9 | Pilot running successfully |
| Innovation challenge presentation | Demonstrate SMART-Q prototype | All phases complete | Presentation delivered |

## 4. Milestone dependencies

```
Phase 4.3.5 (docs) → Phase 4.4 (hardening) → Phase 4.5 (AI selection)
     ↓                              ↓                    ↓
Phase 4.6 (AI integration) ← Phase 4.7 (notifications) ← Phase 4.8 (prediction)
     ↓                              ↓                    ↓
Phase 4.9 (WebSocket) ← Phase 4.10 (multi-university) ← Phase 4.11 (pilot)
```

## 5. Completion criteria definition

A phase is considered complete when:
- All planned functionality for that phase is implemented.
- Backend test suite passes (220+ tests).
- Frontend TypeScript, ESLint, and production build pass.
- Documentation is updated to reflect the changes.
- The phase has been reviewed and approved.

## 6. Verified vs planned distinction

| Item | Status | Evidence |
|------|--------|----------|
| Core student/staff/admin queue lifecycle | Verified | 220 backend tests passing; source code inspection |
| Login for all three roles | Verified | Step 4.2.7 live confirmation |
| Database path correction | Verified | Step 4.2.7; `database.py` uses absolute app-relative path |
| Duplicate active ticket prevention | Verified | Step 4.3.2.1; backend 409 + frontend per-service blocking |
| Server-side ticket recovery | Verified | Step 4.3.2.1; `GET /api/tickets/my` integrated into dashboard |
| Responsive dashboard UI | Verified | Steps 4.3.2.2–4.3.2.6; CSS breakpoints for desktop/laptop/tablet/mobile |
| Audit logging for admin actions | Verified | `audit.py`; `test_admin_services.py` |
| Last-active-admin protection | Verified | `admin.py:370-384`, `admin.py:472-489` |
| AI model evaluation (Phase 4.5.2) | Verified | Three models benchmarked (Llama, Mistral, Phi); Llama preferred; report at `C:\SMART-Q-Benchmark\` |
| Conversational AI assistant | Planned | PRD FR-10; no AI code in repository |
| Student notifications | Planned | PRD FR-11; polling only, no push/WebSocket |
| Queue wait-time prediction | Planned | PRD FR-12; no `completed_at` column |
| Token revocation/logout | Planned | PRD FR-14; no `jti` or blocklist |
| WebSocket real-time updates | Planned | PRD FR-13; 5-second polling only |

---

**Document status:** Draft  
**Repository:** `C:\Users\HP\Documents\SMART-Q`  
**Source of truth:** Repository source code, git history, and completed development reports (Steps 4.2.1–4.3.4).
