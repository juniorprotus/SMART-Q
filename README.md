
# SMART-Q

**Smart University Queue Management System**

SMART-Q is a web-based queue management system designed to improve service delivery in university environments. It aims to reduce physical queues, improve service accessibility, and provide administrators with better visibility into queue operations.

Developed for the **4th UoE Innovation Challenge**, SMART-Q provides a centralized platform for students, service staff, and administrators to manage university service queues.

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [User Roles](#user-roles)
- [Project Structure](#project-structure)
- [Installation and Setup](#installation-and-setup)
- [Testing](#testing)
- [Project Documentation](#project-documentation)
- [Development Roadmap](#development-roadmap)
- [AI Model Evaluation](#ai-model-evaluation)
- [Project Status](#project-status)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)

## Project Overview

SMART-Q digitizes the process of joining, managing, and monitoring university service queues.

The system enables students to obtain queue tickets digitally, staff to manage service queues, and administrators to oversee service operations through dedicated dashboards.

## Problem Statement

Traditional university service queues often result in:

- Long waiting times.
- Physical congestion at service offices.
- Limited visibility into queue progress.
- Inefficient service allocation.
- Difficulty monitoring service performance.
- Poor coordination between students and service personnel.

SMART-Q addresses these challenges through a centralized digital queue management platform.

## Project Objectives

- Reduce unnecessary physical queuing.
- Improve access to university services.
- Provide real-time queue visibility.
- Enable efficient ticket management.
- Improve administrative oversight.
- Maintain auditable records of system activities.
- Establish a foundation for future intelligent service assistance.

## Key Features

### Student Dashboard

- Browse available university services.
- Join service queues digitally.
- Obtain queue tickets.
- Monitor active tickets and queue progress.
- View service availability.
- Automatically refresh service and queue information.

### Staff Dashboard

- View assigned services.
- Monitor service queues.
- Manage student tickets.
- Update ticket lifecycle statuses.
- Automatically refresh service assignments.

### Administrator Dashboard

- Manage university services.
- Manage service availability.
- Assign staff to services.
- Monitor queue operations.
- Oversee system activities.

### Core System Features

- Role-based access control.
- JWT-based authentication.
- Queue ticket lifecycle management.
- Automated queue updates.
- Audit logging.
- Authentication rate limiting.
- Service availability validation.
- Responsive web interface.

## System Architecture

SMART-Q follows a client-server architecture with a RESTful backend API.

```text
Students / Staff / Administrators
               |
               v
       React Frontend
               |
               v
       FastAPI Backend
               |
               v
     SQLAlchemy ORM
               |
               v
       SQLite Database
```

The frontend provides role-specific interfaces, while the backend handles business logic, authentication, service management, queue processing, and database operations.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React |
| Frontend Language | TypeScript |
| Build Tool | Vite |
| Backend | FastAPI |
| Backend Language | Python |
| Database | SQLite |
| ORM | SQLAlchemy |
| Authentication | JWT |
| Backend Testing | Pytest |
| Version Control | Git |
| Repository Hosting | GitHub |

## User Roles

| Role | Responsibilities |
|---|---|
| Student | Join queues and monitor tickets |
| Staff | Manage assigned service queues |
| Administrator | Manage services, assignments, and system operations |

## Project Structure

```text
SMART-Q/
├── backend/
│   ├── app/
│   │   ├── routers/
│   │   ├── services/
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── rate_limit.py
│   │   └── schemas.py
│   └── tests/
├── frontend/
│   └── src/
│       ├── api/
│       ├── components/
│       └── types/
├── docs/
│   ├── 01_Project_Concept_Note.md
│   ├── 02_Product_Requirements_Document.md
│   ├── 03_Master_Development_Roadmap.md
│   ├── 04_Outstanding_Issues_Register.md
│   └── 05_Specialist_Security_Review_Handoff.md
└── README.md
```

## Installation and Setup

### Prerequisites

- Python 3.12
- Node.js and npm
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/juniorprotus/SMART-Q.git
cd SMART-Q
```

### 2. Set Up the Backend

Navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python -m venv .venv
```

Activate the virtual environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the backend dependencies using the repository's dependency configuration.

Start the backend using the project's configured FastAPI entry point.

### 3. Set Up the Frontend

Open a separate terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open the local development URL displayed in the terminal.

### 4. Configuration

Configure the required environment variables before starting the application.

Do not commit environment files, database files, credentials, or private configuration to version control.

## Testing

SMART-Q includes automated backend regression tests and frontend build validation.

### Backend Tests

Run from the backend directory:

```bash
python -m pytest
```

### Frontend Validation

Run from the frontend directory:

```bash
npm run build
```

For lint validation:

```bash
npm run lint
```

### Latest Verified Test Results

| Validation | Result |
|---|---|
| Backend automated tests | 259 passed |
| Authentication tests | 22 passed |
| Frontend production build | Passed |
| Staff assignment refresh | Passed |
| Student service refresh | Passed |
| Authentication rate limiting | Tested |

## Project Documentation

Detailed project documentation is available in the [`docs/`](./docs/) directory.

| Document | Purpose |
|---|---|
| [Project Concept Note](./docs/01_Project_Concept_Note.md) | Project vision and justification |
| [Product Requirements Document](./docs/02_Product_Requirements_Document.md) | Functional and product requirements |
| [Master Development Roadmap](./docs/03_Master_Development_Roadmap.md) | Development phases and progress |
| [Outstanding Issues Register](./docs/04_Outstanding_Issues_Register.md) | Known issues and resolution status |
| [Specialist Security Review Handoff](./docs/05_Specialist_Security_Review_Handoff.md) | Specialist review requirements |

## Development Roadmap

| Phase | Status |
|---|---|
| Core backend development | Implemented |
| Frontend dashboard development | Implemented |
| Queue management | Implemented |
| Administrative management | Implemented |
| Audit logging | Implemented |
| System hardening | In progress |
| Specialist security review | Pending |
| University-verified knowledge base | Blocked pending hardening |
| Local AI model evaluation | Completed |
| Production AI integration | Not approved |

## AI Model Evaluation

SMART-Q has undergone a separate evaluation of locally hosted language models to assess their suitability for future intelligent service assistance.

Models evaluated include:

- Llama 3.2 3B
- Mistral 7B
- Phi 3.5

The evaluation considered:

- Factual accuracy.
- Grounding in supplied information.
- Response completeness.
- Missing-data handling.
- Privacy compliance.
- Language quality.
- Response latency.

Llama 3.2 3B emerged as the preferred candidate for further consideration, with Mistral 7B as an alternative.

The evaluation identified privacy limitations that must be addressed through application-level controls before production integration.

AI functionality is not currently approved for production integration.

## Project Status

<badge color="warning">Under active development</badge>

SMART-Q has a functional core queue management system and is currently undergoing further hardening and validation.

### Completed Improvements

- Staff assignment refresh.
- Student service availability refresh.
- Ticket lifecycle audit logging.
- Authentication rate limiting.
- Local AI model benchmarking.

### Outstanding Work

- Specialist review of cross-tab authentication and session management.
- Specialist review of token revocation during logout.
- Completion of the system hardening phase.
- University-verified knowledge base development.
- Future production readiness assessment.

The system should not be considered production-ready until outstanding deployment blockers have been resolved.

## Contributing

Contributions, technical reviews, and constructive feedback are welcome.

Before contributing:

1. Review the project documentation.
2. Review the outstanding issues register.
3. Create a separate development branch.
4. Follow the existing project structure and coding conventions.
5. Validate changes using the relevant tests.
6. Submit changes through a pull request.

Authentication and session-management changes require appropriate specialist review.

## License

A project license has not yet been specified.

## Author

**Protus Junior Onyango**

Diploma in Information Technology

University of Eldoret

Developed for the 4th UoE Innovation Challenge.

---

**Repository:** [SMART-Q on GitHub](https://github.com/juniorprotus/SMART-Q)
