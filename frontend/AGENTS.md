
# SMART-Q — AI Development Guidelines

## 1. Project Overview

SMART-Q is an intelligent virtual queue management
system for universities.

Initial target institution:
University of Eldoret, Kenya.

The system should eventually support multiple
university departments and service points.

## 2. User Roles

- Student
- Staff
- Administrator
- Super Administrator

## 3. Technology Stack

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS

Backend:
- Python
- FastAPI
- SQLAlchemy
- Alembic

Database:
- SQLite for initial development
- PostgreSQL for production

Real-time communication:
- WebSockets

AI:
- Python
- Scikit-learn

## 4. Architecture

- Keep frontend and backend separate.
- Use REST APIs for normal operations.
- Use WebSockets for live queue updates.
- Keep business logic in service modules.
- Use reusable React components.
- Validate all backend inputs.
- Implement role-based permissions.

## 5. Development Rules

- Work in small, testable milestones.
- Never generate the entire application at once.
- Inspect existing files before modifying them.
- Do not overwrite working functionality without approval.
- Explain significant architectural decisions.
- Run tests after implementing features.
- Avoid unnecessary dependencies.
- Maintain project documentation.

## 6. Security

- Never hardcode passwords or API keys.
- Use environment variables for secrets.
- Validate user input on the backend.
- Enforce authorization on the server.
- Students must not manipulate queue positions.
- Keep an audit trail of important staff actions.

## 7. Product Principles

- Simple student experience.
- Reliable queue ticket generation.
- Accurate queue tracking.
- Accessible responsive interfaces.
- Fast staff operations.
- AI should enhance, not control, essential queue operations.

## 8. Important Restrictions

Do not assume access to official University of Eldoret
systems or student records.

Use simulated data during development until
authorization for real-world integration is obtained.
