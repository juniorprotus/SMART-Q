# SMART-Q — Specialist Security Review Handoff

## Purpose

This document provides a structured handoff for qualified security/specialist review of
two outstanding issues in SMART-Q. It contains only documented facts, affected
components, and open questions. No technical remediation is proposed.

## Scope

- ISSUE-001: Cross-tab account switching (deployment blocker)
- ISSUE-003: Token revocation / logout endpoint

Both issues are reserved for specialist security review. No application code,
authentication logic, session handling, or JWT logic has been modified.

---

## ISSUE-001 — Cross-tab account switching

### 1. Issue identifier, title, priority, and current status

| Field | Value |
|-------|-------|
| ID | ISSUE-001 |
| Title | Cross-tab account switching |
| Priority | Critical |
| Severity | High |
| Status | Open |
| Required review | Qualified security/session review before any fix is applied |

### 2. Problem description

A user logged into one browser tab cannot switch accounts in another tab without
qualified review. Session state is stored in `localStorage` and is not synchronized
across tabs. This is tracked as a separately managed deployment blocker.

### 3. Affected application components (documented)

- `frontend/src/App.tsx` (auth state)
- `frontend/src/api/queueApi.ts` (token storage)
- `backend/app/security.py` (JWT issuance)

### 4. Existing evidence and verification history

- Identified in Step 4.3.3 / Step 4.3.4 restrictions.
- No fix has been implemented. No verification has been performed.
- Cross-tab account-switching is tracked as a separately managed deployment blocker.
- Authentication and session handling are not modified without explicit approval.

### 5. Outstanding acceptance criteria

- Qualified security/session review must be completed before any fix is applied.
- No implementation has been attempted.

### 6. Questions for the qualified security reviewer

1. How should session state be synchronized across browser tabs?
2. Is `localStorage` an appropriate storage mechanism for JWT tokens in this
   application, or should an alternative (e.g., httpOnly cookies, session storage)
   be considered?
3. What are the security implications of allowing account switching across tabs
   without re-authentication?
4. Should cross-tab logout propagation be implemented?
5. Are there OWASP or similar guidelines that should inform the design?

### 7. Implementation and closure require specialist approval

No implementation, modification, or closure of ISSUE-001 may proceed without
qualified security/session review and explicit approval.

---

## ISSUE-003 — Token revocation / logout

### 1. Issue identifier, title, priority, and current status

| Field | Value |
|-------|-------|
| ID | ISSUE-003 |
| Title | Token revocation/logout |
| Priority | High |
| Severity | High |
| Status | Open |
| Required review | Specialist security review before implementation |

### 2. Problem description

No server-side logout endpoint exists. JWTs remain valid until their 60-minute
expiry. Client-side logout only clears `localStorage`; the backend has no
knowledge of logout. No `jti` claim, no token blocklist/revocation table.

### 3. Affected application components (documented)

- `backend/app/security.py` (JWT creation, no `jti`)
- `backend/app/main.py` (no `/api/auth/logout` endpoint)
- `frontend/src/App.tsx:143-200` (client-only logout)
- `frontend/src/api/queueApi.ts` (no logout function)

### 4. Existing evidence and verification history

- Identified in Step 4.2.1 (authentication audit).
- Recommended: add `jti` claim + `token_revocations` table (Alembic migration
  `0004`), `POST /api/auth/logout` auth-required/idempotent/204, optional TTL
  cleanup. Legacy tokens without `jti` should have a defined policy.
- No implementation has been attempted.
- No verification has been performed.

### 5. Outstanding acceptance criteria

- Specialist security review must be completed before implementation.
- Endpoint returns 204; revoked tokens rejected.
- Alembic migration `0004` applies cleanly; existing data valid.
- Legacy tokens without `jti` have a defined policy.

### 6. Questions for the specialist security reviewer

1. Should `jti` be added to all new tokens, and what is the migration policy for
   legacy tokens issued without `jti`?
2. What revocation storage mechanism is appropriate (database table, Redis, etc.)?
3. Should revoked tokens be cleaned up via TTL, and what is the appropriate
   retention period?
4. Is idempotent logout (returning 204 even if already revoked) acceptable?
5. How should the frontend handle logout when the backend is unreachable?
6. What are the implications of 60-minute token expiry without revocation?
7. Should token refresh be considered alongside revocation?

### 7. Implementation and closure require specialist approval

No implementation, modification, or closure of ISSUE-003 may proceed without
specialist security review and explicit approval.

---

## Phase 4.4 impact

Phase 4.4 (System hardening and verification) cannot be marked complete while
ISSUE-001 and ISSUE-003 remain open. ISSUE-003 is a listed Phase 4.4 activity
with unmet completion criteria. ISSUE-001 is a Critical deployment blocker.

## Phase 4.5.1 dependency

Phase 4.5.1 (University-verified knowledge base) is blocked until Phase 4.4 is
complete. Phase 4.4 completion requires resolution of ISSUE-003.

## Document status

- **Created:** `docs/05_Specialist_Security_Review_Handoff.md`
- **Repository:** `C:\Users\HP\Documents\SMART-Q`
- **Source of truth:** `docs/04_Outstanding_Issues_Register.md`, `docs/03_Master_Development_Roadmap.md`
- **No application code modified.** No tests run. No commits or pushes.
