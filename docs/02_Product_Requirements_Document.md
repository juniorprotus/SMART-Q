# SMART-Q — Product Requirements Document (PRD)

## 1. Product overview

SMART-Q is an intelligent virtual queue management platform for universities, initially targeting the University of Eldoret, Kenya. Students join service queues remotely through a web dashboard, track their queue position and estimated waiting time, and receive status updates. University staff manage service requests via a centralized staff console. Administrators manage staff accounts, service assignments, and service visibility through an administrator console with full audit logging.

## 2. User roles and permissions

| Role | Capabilities |
|------|--------------|
| Student | Register, login, view available services, create tickets, view queue position and estimated wait, poll ticket status, recover active ticket after refresh |
| Staff | Login, view assigned services, view waiting queue (FIFO), call next ticket, complete serving ticket, cancel waiting ticket |
| Administrator | Login, manage staff accounts (create, activate, deactivate, change role), manage services (create, edit, activate/deactivate), assign staff to services, view audit logs |
| Super Administrator | Planned for multi-university support (not implemented) |

All capabilities are enforced server-side via role-based access control (`require_roles`).

## 3. Functional requirements

### FR-1: Authentication
- Students, staff, and administrators can register/login with email and password.
- Passwords are hashed with Argon2.
- JWT access tokens are issued with a 60-minute expiry.
- Inactive accounts cannot authenticate (HTTP 403).
- Invalid credentials are rejected (HTTP 401).

### FR-2: Student ticket lifecycle
- Students view available (active) services.
- Students create a ticket for a service (HTTP 201).
- One active ticket per student per service; duplicate active ticket creation returns HTTP 409.
- Completed or cancelled tickets do not block new bookings.
- Students view their ticket number, queue position, estimated wait minutes, and status.
- Students recover active tickets after dashboard refresh via server-side `GET /api/tickets/my` (server-side recovery is primary; `localStorage` is a convenience sync).
- Ticket status transitions: waiting → serving → completed/cancelled; waiting → cancelled.

### FR-3: Staff queue management
- Staff view services assigned to them.
- Staff view waiting tickets in FIFO order (by `created_at`, then `id`).
- Staff call the next waiting ticket (transition to serving).
- Staff complete a serving ticket (transition to completed).
- Staff cancel a waiting ticket (transition to cancelled).
- Staff cannot complete a waiting ticket or cancel a serving ticket (HTTP 409).
- One serving ticket per service at a time (enforced by partial unique index and server-side check).

### FR-4: Administrator staff management
- Administrators create staff accounts (email, full name, password).
- Administrators activate/deactivate staff accounts.
- Administrators change staff role (student ↔ staff).
- Last-active-admin protection prevents deactivating/demoting the sole active admin.
- Staff self-deactivation and self-role-change are prohibited.

### FR-5: Administrator service management
- Administrators create services (name, description, average service minutes).
- Administrators edit service name, description, and average service minutes.
- Administrators activate/deactivate services.
- Duplicate service names are rejected (case-insensitive).
- Deactivated services cannot accept new student tickets (HTTP 404).
- Existing tickets on deactivated services remain visible and processable by staff.

### FR-6: Administrator staff-to-service assignments
- Administrators assign staff to services.
- Administrators remove staff service assignments.
- Assignments are unique per (user, service) pair.
- Staff must be active to be assigned.
- Service must be active to receive assignments.

### FR-7: Audit logging
- All administrative actions (user create, activate, deactivate, role change; service create, update, activate, deactivate; staff assignment create, delete) are logged.
- Audit records include actor ID, target user ID, action name, and sanitized detail metadata.
- Sensitive keys (password, token, secret, etc.) are scrubbed before storage.
- Audit records are committed atomically with the business operation.

### FR-8: Data integrity
- SQLite database with SQLAlchemy ORM.
- Partial unique index enforces one serving ticket per service.
- `BEGIN IMMEDIATE` transactions for write operations.
- `IntegrityError` rollback handling.

## 4. Non-functional requirements

| Category | Requirement |
|----------|-------------|
| Performance | Ticket creation, call-next, complete, cancel respond within acceptable web latency on SQLite. |
| Reliability | Database transactions are atomic; concurrent write conflicts are handled via `BEGIN IMMEDIATE` and `IntegrityError` rollback. All newly created tickets set `user_id=current_user.id` (authenticated ownership). 68 historical tickets (created 2026-12-11, before authentication) retain NULL user_id as documented legacy data (ISSUE-004); they cannot be reliably attributed to any user and are preserved as-is. |
| Security | Passwords hashed with Argon2; JWT tokens signed with secret key; sensitive keys redacted from audit logs; RBAC enforced server-side. |
| Usability | Role-based dashboards with loading, empty, and error states; responsive layout for desktop, laptop, tablet, and mobile. |
| Maintainability | Separation of frontend and backend; typed TypeScript interfaces; Pydantic request/response schemas; Alembic migrations. |
| Scalability | Current implementation is single-tenant SQLite; multi-university support requires tenant scoping (not implemented). |

## 5. Existing functionality (implemented and verified)

- Student registration, login, and dashboard.
- Student ticket creation, queue position tracking, status polling.
- Student active-ticket recovery after refresh (server-side via `GET /api/tickets/my`).
- Staff login, assigned-service filtering, waiting queue display (FIFO).
- Staff call-next, complete, cancel operations.
- Administrator staff account CRUD (create, activate, deactivate, change role).
- Administrator service CRUD (create, update, activate/deactivate).
- Administrator staff-to-service assignment CRUD.
- Audit logging for all admin actions.
- Role-based access control on all endpoints.
- Backend test suite: 220 tests passing.
- Frontend: TypeScript, ESLint, and production build all passing.

## 6. Planned functionality (not implemented)

### FR-9: Multi-university support
- Super administrator role.
- Tenant scoping (`university_id`) on users, services, tickets.
- Data isolation between universities.

### FR-10: Conversational AI assistant
- Integrated in the student dashboard.
- Prioritize free/open-source AI models.
- Service discovery assistance and student guidance.

### FR-11: Student notifications
- Ticket status change notifications.
- Queue advancement notifications.
- Push or WebSocket-based delivery (currently 5-second polling only).

### FR-12: Queue prediction and analytics
- Wait-time prediction based on historical completion data.
- Demand forecasting for service capacity planning.

### FR-13: Real-time updates
- WebSocket-based live queue updates (currently 5-second polling).

### FR-14: Token revocation/logout
- Server-side JWT revocation (logout endpoint, token blocklist/jti).

## 5. AI assistant requirements

- Integrated within the student dashboard.
- Free/open-source AI model preferred (no proprietary API dependency).
- Service discovery: help students find the right service for their need.
- Queue guidance: explain queue position and estimated wait.
- Must not compromise student data privacy.

## 6. Notification requirements

- Notify students when their ticket status changes (waiting → serving → completed/cancelled).
- Notify students of queue advancement.
- Delivery mechanism to be determined (WebSocket or push); currently polling-based only.

## 7. Queue prediction requirements

- Predict wait time using historical ticket completion data per service.
- Store `completed_at` on tickets (not currently present — `QueueTicket` has `created_at` only).
- Demand forecasting for staffing and service capacity planning.

## 8. Future multi-university support

- Super administrator role with cross-university oversight.
- `university_id` foreign key on `User`, `Service`, `QueueTicket`.
- Tenant-scoped queries and RBAC.
- Data isolation between universities.

## 9. Acceptance criteria

| Criterion | Status |
|-----------|--------|
| Student can login and create a ticket for an active service | Implemented |
| Student sees queue position and estimated wait | Implemented |
| Student refreshes dashboard and recovers active ticket | Implemented |
| Staff calls next ticket in FIFO order | Implemented |
| Staff completes and cancels tickets | Implemented |
| Administrator creates services and staff accounts | Implemented |
| Administrator activates/deactivates services and staff | Implemented |
| Administrator assigns staff to services | Implemented |
| Admin actions are audit logged | Implemented |
| Duplicate active ticket per student per service rejected | Implemented (409) |
| Deactivated service blocks new tickets but allows finishing existing | Implemented |
| Last-active-admin protection enforced | Implemented |
| Multi-university support | Pending |
| Conversational AI assistant | Pending |
| Student notifications | Pending |
| Queue wait-time prediction | Pending |
| WebSocket real-time updates | Pending |
| Token revocation/logout | Pending |

---

**Document status:** Draft  
**Repository:** `C:\Users\HP\Documents\SMART-Q`  
**Source of truth:** Repository source code and completed development reports (Steps 4.2.1–4.3.4).
