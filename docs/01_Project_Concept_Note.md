# SMART-Q — Project Concept Note

## 1. Problem statement

University students currently waste significant time waiting in physical queues to access administrative and academic services (registration, finance, examinations, library, ICT support, etc.). These queues are unmanaged, opaque, and unpredictable — students have no way to know their position in line, estimated wait time, or whether a service is even available before arriving on campus. The result is lost study time, overcrowded service desks, and a poor student experience.

University staff and administrators lack a centralized tool to manage service queues, monitor demand, assign staff to service desks, and track service utilization across departments.

## 2. Proposed solution

SMART-Q is an intelligent virtual queue management platform that enables students to join service queues remotely through a web dashboard, track their queue position and estimated waiting time in real time, and receive notifications when their ticket is approaching service. University staff manage service requests via a centralized staff console with First-In-First-Out (FIFO) ticket calling, completion, and cancellation. Administrators manage staff accounts, service assignments, service visibility (activation/deactivation), and service configuration through an administrator console with full audit logging.

## 3. Project objectives

- Eliminate physical queue waiting for university services through a virtual queueing system.
- Provide students with real-time queue position and estimated wait time visibility.
- Enable staff to process student tickets in strict FIFO order per service desk.
- Give administrators control over staff accounts, service assignments, and service availability.
- Provide an audit trail for all administrative actions.
- Lay the foundation for multi-university deployment and AI-enhanced service discovery.

## 4. Target users

| Role | Description |
|------|-------------|
| Student | Joins service queues, tracks ticket status, views estimated wait time |
| Staff | Calls next ticket, completes/cancels tickets, manages assigned service desks |
| Administrator | Creates services and staff accounts, assigns staff to services, activates/deactivates services and staff, reviews audit logs |
| Super Administrator | Planned for multi-university support (not yet implemented) |

## 5. Innovation and differentiation

- **Virtual queueing**: Students join queues remotely instead of waiting in physical lines.
- **Real-time status**: Students see queue position and estimated wait minutes; staff see waiting and serving tickets per desk.
- **Role-based access control**: Strict separation of student, staff, and administrator capabilities enforced server-side.
- **Audit logging**: All administrative actions are recorded with actor, target, action, and sanitized detail metadata.
- **Planned AI assistant**: Integrated conversational AI for service discovery and guidance, prioritizing free/open-source models.

## 6. Expected impact

- Reduced physical queue congestion at university service desks.
- Improved student time management and study productivity.
- Better staff workload distribution and service desk utilization.
- Data-driven service demand visibility for university planning.
- A demonstrable prototype suitable for an innovation challenge.

## 7. Project scope

### In scope (implemented)

- Student registration, login, and dashboard.
- Student ticket creation, queue position tracking, and status polling.
- Staff login, assigned-service queue management, call-next/complete/cancel.
- Administrator staff account management (create, activate, deactivate, change role).
- Administrator service management (create, edit, activate/deactivate).
- Administrator staff-to-service assignments with audit logging.
- Role-based access control (RBAC) enforced server-side.
- JWT-based authentication with Argon2 password hashing.
- SQLite database with Alembic migrations.

### Out of scope (planned, not implemented)

- Multi-university support (super administrator, tenant scoping).
- Conversational AI assistant.
- Student notifications (push/WebSocket).
- Queue wait-time prediction and demand forecasting.
- WebSocket-based real-time updates (currently 5-second polling).
- Production PostgreSQL deployment.

## 8. Future expansion

- Multi-university deployment with super administrator and data isolation per university.
- Integrated conversational AI assistant using free/open-source models.
- Student notifications (ticket status changes, queue advancement).
- Queue wait-time prediction based on historical completion data.
- Demand forecasting for service capacity planning.

---

**Document status:** Draft  
**Repository:** `C:\Users\HP\Documents\SMART-Q`  
**Source of truth:** Repository source code and completed development reports (Steps 4.2.1–4.3.4).
