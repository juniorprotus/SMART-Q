# SMART-Q — University Queue Management System

**SMART-Q** is a web-based university queue management system designed to improve how students access university services and how university staff manage service queues.

The system provides a centralized platform for queue ticket submission, service management, queue monitoring, and administrative oversight. Its goal is to reduce unnecessary physical waiting, improve service organization, and make queue operations more transparent and efficient.

Developed as a project for the **4th University of Eldoret Innovation Challenge**.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Objectives](#objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Testing](#testing)
- [Security and Data Protection](#security-and-data-protection)
- [Development Status](#development-status)
- [Project Documentation](#project-documentation)
- [Future Development](#future-development)
- [Contributing](#contributing)
- [License](#license)

---

## Project Overview

University students frequently interact with different administrative and academic service departments. These interactions can involve long waiting periods, inefficient queue organization, and limited visibility into service availability.

SMART-Q addresses these challenges through a centralized digital queue management platform.

The system provides separate interfaces for students, staff, and administrators, allowing each user category to perform its designated activities.

## Objectives

SMART-Q aims to:

1. Digitize university service queue management.
2. Reduce unnecessary physical waiting and congestion.
3. Allow students to request queue tickets electronically.
4. Help staff manage assigned services and process queues.
5. Provide administrators with tools for managing university services.
6. Improve transparency and visibility of queue operations.
7. Maintain audit records of important queue-related activities.

## Key Features

### Student Dashboard
- View available university services.
- Submit queue ticket requests.
- View ticket and queue status.
- Access relevant queue information.
- Automatically refresh service availability and queue information.

### Staff Dashboard
- View assigned services.
- Monitor queue activity.
- Manage tickets within assigned services.
- Receive updated service assignments.
- Refresh queue information automatically.

### Administrator Dashboard
- Manage university services.
- Access administrative service-management functionality.
- Monitor and oversee service configuration.

### Backend and System Features
- REST API built with FastAPI.
- Database persistence using SQLAlchemy and SQLite.
- Authentication and role-based access functionality.
- Authentication endpoint rate limiting.
- Ticket lifecycle audit logging.
- Backend validation of service availability during ticket creation.

---

## System Architecture

SMART-Q uses a client-server architecture.

| Component | Responsibility |
|---|---|
| Frontend | User interfaces and client-side interactions |
| Backend | API endpoints, business logic, validation and authentication |
| Database | Persistent storage of application data |
| REST API | Communication between frontend and backend |

The frontend communicates with the backend through HTTP API requests. The backend processes requests, applies validation and business rules, and interacts with the database.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy |
| Database | SQLite |
| Styling | CSS |
| Testing | Pytest, TypeScript compiler, frontend build tools |
| Version Control | Git and GitHub |

---

## Project Structure

The repository is organized into the following main directories:

```text
SMART-Q/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── schemas.py
│   │   ├── rate_limit.py
│   │   ├── routers/
│   │   └── services/
│   │
│   └── tests/
│
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   └── types/
│   │
│   └── package.json
│
├── docs/
│   ├── 01_Project_Concept_Note.md
│   ├── 02_Product_Requirements_Document.md
│   ├── 03_Master_Development_Roadmap.md
│   ├── 04_Outstanding_Issues_Register.md
│   └── 05_Specialist_Security_Review_Handoff.md
│
└── README.md
```

---

## Getting Started

### Prerequisites

Ensure that the following software is installed:

- Python 3.12 or compatible version.
- Node.js and npm.
- Git.

### 1. Clone the repository

```bash
git clone https://github.com/juniorprotus/SMART-Q.git
cd SMART-Q
```

### 2. Set up the backend

Open a terminal in the project directory:

```powershell
cd backend
```

Create a Python virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the backend dependencies using the repository's dependency file:

```powershell
pip install -r requirements.txt
```

Start the FastAPI development server:

```powershell
uvicorn app.main:app --reload
```

The backend should be available at:

```text
http://127.0.0.1:8000
```

FastAPI interactive API documentation is normally available at:

```text
http://127.0.0.1:8000/docs
```

### 3. Set up the frontend

Open another terminal:

```powershell
cd frontend
```

Install dependencies:

```powershell
npm install
```

Start the development server:

```powershell
npm run dev
```

Vite normally makes the frontend available at:

```text
http://localhost:5173
```

**Note:** Confirm the dependency file names, required environment variables, and configured frontend API URL against the current repository before following these instructions. The backend and frontend must both be running for the application to operate correctly.

---

## Testing

SMART-Q includes backend automated tests and frontend build checks.

### Backend tests

From the backend directory, activate the virtual environment and run:

```powershell
pytest
```

### Frontend checks

From the frontend directory:

```powershell
npx tsc -b
npm run build
```

The development team has previously verified:

- 259 backend tests passing.
- Authentication and rate-limiting regression tests.
- Frontend TypeScript compilation.
- Frontend production build.
- Browser-based verification of selected dashboard functionality.

These results represent the development checkpoint and may change as the project evolves.

---

## Security and Data Protection

Security is an important consideration in SMART-Q.

Implemented security-related functionality includes:

- Authentication and role-based access functionality.
- Rate limiting on login and registration endpoints.
- Backend validation of service availability.
- Audit logging for important ticket lifecycle activities.

Two authentication/session-management issues remain open and require specialist review:

| Issue | Description | Status |
|---|---|---|
| ISSUE-001 | Cross-tab authentication and session management | Awaiting specialist review |
| ISSUE-003 | JWT token revocation during logout | Awaiting specialist review |

These issues are documented in the outstanding issues register and specialist security review handoff.

**Important:** SMART-Q is an ongoing academic development project. It should not be considered production-ready until outstanding security concerns have been reviewed and appropriately addressed.

Do not commit credentials, environment files, private keys, database files containing personal information, or real student records to the repository.

---

## Development Status

SMART-Q is under active development.

The following development activities have been completed or implemented:

- Core student, staff, and administrator dashboard functionality.
- Queue ticket management functionality.
- Administrative service management.
- Ticket lifecycle audit logging.
- Student service availability refresh.
- Staff service assignment refresh.
- Authentication endpoint rate limiting.
- Local AI model evaluation and comparative benchmarking.

### Outstanding work

- Specialist review of cross-tab authentication and session management.
- Specialist review of JWT token revocation during logout.
- Completion of the remaining Phase 4.4 security hardening requirements.
- Development of the university-verified knowledge base under Phase 4.5.1.

---

## Project Documentation

Additional project documentation is available in the [`docs/`](docs/) directory.

| Document | Description |
|---|---|
| [Project Concept Note](docs/01_Project_Concept_Note.md) | Project background, problem statement and objectives |
| [Product Requirements Document](docs/02_Product_Requirements_Document.md) | Functional and non-functional requirements |
| [Master Development Roadmap](docs/03_Master_Development_Roadmap.md) | Development phases, milestones and implementation progress |
| [Outstanding Issues Register](docs/04_Outstanding_Issues_Register.md) | Documented issues and their current status |
| [Specialist Security Review Handoff](docs/05_Specialist_Security_Review_Handoff.md) | Technical information prepared for security review |

---

## Future Development

Planned development activities include:

- Completing outstanding authentication and session-management security reviews.
- Completing the remaining security hardening requirements.
- Developing a university-verified knowledge base.
- Evaluating appropriate AI-assisted student support capabilities.
- Improving system reliability, usability, and operational readiness.

AI model benchmarking has been conducted separately. No production AI integration is currently approved.

---

## Contributing

SMART-Q is an academic software development project.

Contributions, technical feedback, testing, and recommendations are welcome, particularly in areas involving usability, software quality, accessibility, and system reliability.

Any proposed changes should preserve existing functionality and follow the project's documented development and security review requirements.

---

## License

No open-source license has currently been specified for this repository. All rights and permissions remain with the project owner unless a license is added.

---

**Project:** SMART-Q — University Queue Management System  
**Institution:** University of Eldoret  
**Project:** 4th UoE Innovation Challenge  
**Repository:** https://github.com/juniorprotus/SMART-Q.git
