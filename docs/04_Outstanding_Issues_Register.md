# SMART-Q — Outstanding Issues Register

## 1. Purpose

This register tracks all known outstanding issues, defects, and risks identified during SMART-Q development (Steps 4.2.1 through 4.3.4). Each issue records its status, priority, impact, and required review. No fixes are implemented in this step.

## 2. Issue register

### ISSUE-001: Cross-tab account switching — deployment blocker

| Field | Value |
|-------|-------|
| ID | ISSUE-001 |
| Title | Cross-tab account switching |
| Status | Open |
| Priority | Critical |
| Severity | High |
| Impact | A user logged into one browser tab cannot switch accounts in another tab without qualified review; session state is stored in `localStorage` and not synchronized across tabs. |
| Required review | Qualified security/session review before any fix is applied. |
| Affected components | `frontend/src/App.tsx` (auth state), `frontend/src/api/queueApi.ts` (token storage), `backend/app/security.py` (JWT issuance) |
| Identified in | Step 4.3.3 / Step 4.3.4 restrictions |
| Notes | Cross-tab account-switching is tracked as a separately managed deployment blocker. Do not modify authentication or session handling without approval. |

### ISSUE-002: Staff assignment refresh

| Field | Value |
|-------|-------|
| ID | ISSUE-002 |
| Title | Staff assignment refresh |
| Status | Resolved |
| Priority | Medium |
| Severity | Medium |
| Impact | An administrator assigns a service to a staff member, but the staff member's dashboard did not reflect the new assignment until they logged out and back in. `assignedServiceIds` was a login-time snapshot stored in localStorage and not refreshed during a live session. |
| Required review | Product/front-end review complete — implementation approved and validated. |
| Affected components | `frontend/src/components/StaffDashboard.tsx` (mount-time `initServices` plus periodic assignment refresh); `frontend/src/api/queueApi.ts` (new `fetchStaffProfile()` → `GET /api/auth/me`; new `STAFF_ASSIGNMENT_REFRESH_INTERVAL_MS`) |
| Identified in | Step 4.3.4 (AW-09 clarification) |
| Notes | Implemented in Phase 4.4.5.1. The staff dashboard now refreshes assigned services approximately every 30 seconds (separate from the five-second queue poll) and when the dashboard becomes visible again or regains focus. Newly assigned services appear, removed/deactivated services disappear, invalid selections are cleared, and valid selections are preserved. Backend tests, TypeScript validation, ESLint, and production build all passed. Live browser verification remains outstanding. Staff ticket queue polling continues to work unchanged. |

### ISSUE-003: Token revocation/logout

| Field | Value |
|-------|-------|
| ID | ISSUE-003 |
| Title | Token revocation/logout |
| Status | Open |
| Priority | High |
| Severity | High |
| Impact | No server-side logout endpoint exists. JWTs remain valid until their 60-minute expiry. Client-side logout only clears `localStorage`; the backend has no knowledge of logout. No `jti` claim, no token blocklist/revocation table. |
| Required review | Specialist security review before implementation. |
| Affected components | `backend/app/security.py` (JWT creation, no `jti`), `backend/app/main.py` (no `/api/auth/logout` endpoint), `frontend/src/App.tsx:143-200` (client-only logout), `frontend/src/api/queueApi.ts` (no logout function) |
| Identified in | Step 4.2.1 (authentication audit) |
| Notes | Recommended: add `jti` claim + `token_revocations` table (Alembic migration `0004`), `POST /api/auth/logout` auth-required/idempotent/204, optional TTL cleanup. Legacy tokens without `jti` should have a defined policy. |

### ISSUE-004: QueueTicket.user_id NOT NULL constraint — documented legacy-data compatibility decision

| Field | Value |
|-------|-------|
| ID | ISSUE-004 |
| Title | QueueTicket.user_id nullable — legacy data compatibility decision |
| Status | Deferred (documented decision) |
| Priority | Medium |
| Severity | Medium |
| Impact | `QueueTicket.user_id` is nullable in the database schema (`backend/app/models.py:135-137`). 68 historical tickets (created 2026-12-11, before authentication was introduced) have NULL user_id and cannot be reliably attributed to any user. 11 of these are still active (1 serving, 10 waiting). The NOT NULL migration is deferred; historical tickets are preserved as-is with NULL user_id. Newly created tickets always set `user_id=current_user.id` (`main.py:426`), so authenticated ownership is enforced going forward. |
| Required review | No migration required under current data model. Revisit only if a future data model change requires NOT NULL user_id and historical NULL rows can be resolved. |
| Affected components | `backend/app/models.py:135-137` (`QueueTicket.user_id`), `backend/app/main.py:423-427` (ticket creation), `backend/app/main.py:511-516` (ticket ownership check) |
| Identified in | Step 4.3.1 (data lifecycle review); Phase 4.4.1/4.4.2 (database preflight and historical investigation) |
| Notes | Preflight found 81 total tickets: 68 NULL user_id (legacy, pre-auth), 13 non-NULL (post-auth, all referencing valid users). 11 NULL-owner tickets are still active. No orphaned FK references. No ticket lifecycle audit records exist to recover ownership (ISSUE-005). Decision: preserve all 68 historical tickets, do not fabricate ownership, do not create placeholder users, do not delete or cancel tickets, retain nullable user_id, defer migration 0004. |

### ISSUE-005: Ticket lifecycle audit logging

| Field | Value |
|-------|-------|
| ID | ISSUE-005 |
| Title | Ticket lifecycle audit logging |
| Status | Resolved |
| Priority | Medium |
| Severity | Medium |
| Impact | Ticket lifecycle events (create, call-next/serving, complete, cancel) now write to `AuditLog`. Audit records stage on the same SQLAlchemy session as the ticket change and commit atomically. Four new action constants added (`ticket.create`, `ticket.call_next`, `ticket.complete`, `ticket.cancel`) and instrumented into `create_ticket`, `call_next_ticket`, `complete_ticket`, and `cancel_ticket` via `transition_ticket_status`. Failed/invalid/duplicate operations generate no audit record. Legacy NULL-ownership tickets remain compatible. 13 regression tests added; full backend suite passes (246 → 248 tests). |
| Required review | Backend review complete — implementation and validation reviewed. |
| Affected components | `backend/app/services/audit.py` (action constants), `backend/app/main.py` (ticket endpoint instrumentation), `backend/tests/test_queue_management.py` (TicketLifecycleAuditTests) |
| Identified in | Step 4.3.1 (administrator workflow audit, finding A2) |
| Notes | Implemented in Phase 4.4.4.1. No migration required; `log_action` stages but never commits, preserving existing transaction boundaries. |

### ISSUE-006: Student dashboard service availability refresh

| Field | Value |
|-------|-------|
| ID | ISSUE-006 |
| Title | Student dashboard service availability refresh |
| Status | Resolved |
| Priority | Medium |
| Severity | Medium |
| Impact | Deactivated services remained visible to students until manual page refresh; newly activated services did not appear automatically. Backend already rejected inactive services at queue creation (`create_ticket` checks `is_active`). |
| Required review | Frontend review complete — implementation and live browser verification passed. |
| Affected components | `frontend/src/components/StudentDashboard.tsx` (service refresh effect); `frontend/src/api/queueApi.ts` (`fetchServices`) |
| Identified in | Step 4.3.5 (student dashboard service refresh assessment) |
| Notes | Implemented and verified. Live browser verification passed: deactivated services disappear from the student dashboard without a page reload; reactivated services reappear; the UI prevents selecting an already deactivated service. Independent backend HTTP 400 rejection testing was not separately verified (backend validation already existed and was not modified). TypeScript, ESLint, and production build all pass. Ticket polling unchanged. |

### ISSUE-007: Authentication endpoint rate limiting

| Field | Value |
|-------|-------|
| ID | ISSUE-007 |
| Title | Authentication endpoint rate limiting |
| Status | Implemented and tested |
| Priority | Medium |
| Severity | Medium |
| Impact | Login and registration endpoints were unprotected against brute-force attempts. |
| Required review | Backend review complete — implementation and validation reviewed. |
| Affected components | `backend/app/rate_limit.py` (new), `backend/app/main.py` (rate-limit dependencies), `backend/tests/test_auth.py` (12 new tests) |
| Identified in | Phase 4.4 (system hardening) |
| Notes | Implemented: thread-safe in-memory sliding-window rate limiter. Login: 10 requests per IP per 15 minutes; 5 requests per normalized email per 15 minutes. Registration: 5 requests per IP per 15 minutes. HTTP 429 with `Retry-After` header. No new dependencies, no database migrations, no JWT/password/session changes. Verification: 259 backend tests passed (22 auth tests, 12 new rate-limiting tests). Normal login and registration tested successfully. Live HTTP 429 observed in browser Network panel. Exact per-email and per-IP threshold behaviour was not independently confirmed. No claim of complete live threshold verification. |

## 3. Issues by priority

| Priority | Issues |
|----------|--------|
| Critical | ISSUE-001 (cross-tab account switching) |
| High | ISSUE-003 (token revocation/logout) |
| Medium | ISSUE-002 (staff assignment refresh), ISSUE-005 (ticket audit logging), ISSUE-007 (authentication rate limiting) |
| Deferred | ISSUE-004 (user_id nullable — legacy-data compatibility decision) |

## 4. Issues by required review type

| Review type | Issues |
|-------------|--------|
| Qualified security/session review | ISSUE-001 |
| Specialist security review | ISSUE-003 |
| Product/front-end review | ISSUE-002 |
| Backend review | ISSUE-005 |
| No active review required | ISSUE-004 (documented legacy-data compatibility decision) |

## 5. Constraints

- No fixes are implemented during Step 4.3.5 (documentation only).
- No application source code, database, or configuration changes are made.
- Cross-tab account switching remains a separately tracked deployment blocker.
- Authentication and session handling are not modified without explicit approval.

## 6. Phase 4.5.2 AI evaluation status

Phase 4.5.2 (AI model evaluation) is complete. Three models were benchmarked:
Llama 3.2 3B (preferred), Mistral 7B (alternative), Phi 3.5 (not recommended).
No production AI integration has been approved. See
`C:\SMART-Q-Benchmark\PHASE_4_5_2_FINAL_MODEL_COMPARATIVE_EVALUATION.md`.

---

**Document status:** Draft  
**Repository:** `C:\Users\HP\Documents\SMART-Q`  
**Source of truth:** Completed development reports (Steps 4.2.1–4.3.4).
