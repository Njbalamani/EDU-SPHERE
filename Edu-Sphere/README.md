# EduSphere

A production-style, AI-assisted Learning Management System built with Django, Django REST Framework, PostgreSQL, Redis, Celery and scikit-learn. EduSphere is a full application with real enrollments, saved progress, graded assignments, timed examinations, live analytics, verifiable certificates and role-separated dashboards for students, teachers and administrators.

## Table of contents

- [Highlights](#highlights)
- [Architecture and flow diagrams](#architecture-and-flow-diagrams)
- [Technology stack](#technology-stack)
- [Requirements](#requirements)
- [Installation](#installation)
- [Environment variables](#environment-variables)
- [Demo accounts](#demo-accounts)
- [Tests and quality checks](#tests-and-quality-checks)
- [REST API](#rest-api)
- [Security model](#security-model)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [License](#license)

## Highlights

| Area | Capability |
| --- | --- |
| Identity | Email-based login, registration, profile management, student/teacher/admin roles |
| Learning | Courses, modules, lessons, video uploads, secure media links, resume position and progress tracking |
| Assessment | Assignments with validated uploads, grading and feedback; timed MCQ exams with automatic scoring |
| Intelligence | TF-IDF course recommendations, mastery analysis, practice generation and conversational assistant |
| Analytics | Live dashboards for completion, grades, exam performance, activity streaks and learning gaps |
| Credentials | Unique certificate IDs, generated PDFs and public verification |
| Operations | In-app notifications, Celery email delivery, scheduled reminders, audit trail and health endpoint |
| Interface | Glassmorphism UI with GSAP, Chart.js, Three.js and a React chat widget; no Bootstrap |

## Architecture and flow diagrams

### System architecture

```mermaid
flowchart LR
  subgraph Client
    UI[Premium Django templates<br/>GSAP + Chart.js + Three.js + React]
    APIClient[REST API clients]
  end

  subgraph Application[EduSphere application]
    Views[Django views and dashboards]
    DRF[Django REST Framework]
    Services[Domain services<br/>AI, analytics, exams, certificates, notifications]
    Models[Models and RBAC permissions]
  end

  subgraph Data[Infrastructure]
    DB[(PostgreSQL / SQLite)]
    Redis[(Redis)]
    Workers[Celery worker and beat]
    Files[(Protected media and PDFs)]
    SMTP[(SMTP provider)]
  end

  UI --> Views
  APIClient --> DRF
  Views --> Services
  DRF --> Services
  Services --> Models
  Models --> DB
  Services --> Workers
  Workers --> Redis
  Workers --> SMTP
  Services --> Files
```

### Role and request flow

```mermaid
sequenceDiagram
  participant User
  participant Browser
  participant Django
  participant RBAC
  participant Services
  participant Database

  User->>Browser: Sign in with email and password
  Browser->>Django: POST /accounts/login/
  Django->>Database: Authenticate custom User model
  Database-->>Django: User record and role
  Django-->>Browser: Session cookie and role dashboard URL
  Browser->>Django: Request course, exam or AI page
  Django->>RBAC: Check student, teacher or admin role
  RBAC-->>Django: Allow or deny
  Django->>Services: Execute domain operation
  Services->>Database: Read or write transactional records
  Database-->>Services: Persisted state
  Services-->>Django: Live metrics, results or files
  Django-->>Browser: Rendered page, JSON or protected file
```

### Learning and assessment lifecycle

```mermaid
flowchart TD
  A[Teacher publishes course] --> B[Student enrolls]
  B --> C[Student watches lessons]
  C --> D[Progress recorded per lesson]
  D --> E{All lessons complete?}
  E -- No --> F[AI recommends next step]
  F --> C
  E -- Yes --> G[Certificate issued and PDF generated]
  B --> H[Teacher publishes assignment or quiz]
  H --> I[Student submits work or exam attempt]
  I --> J[Validation and objective evaluation]
  J --> K[Grade, feedback and notification]
  K --> L[Analytics and mastery update]
  L --> F
```

### Deployment flow

```mermaid
flowchart LR
  A[Developer push] --> B[GitHub Actions CI]
  B --> C[Install requirements]
  C --> D[Django check and migration check]
  D --> E[Migrate test database]
  E --> F[Run 57 tests]
  F --> G[Collect static files]
  G --> H[Deploy with Docker Compose<br/>web + PostgreSQL + Redis + Celery]
```

### Entity relationship model

```mermaid
erDiagram
  User ||--o| StudentProfile : has
  User ||--o| TeacherProfile : has
  User ||--o{ Enrollment : enrolls
  Course ||--o{ CourseModule : contains
  CourseModule ||--o{ Lesson : contains
  Enrollment ||--o{ LessonProgress : tracks
  Course ||--o{ Assignment : has
  Assignment ||--o{ Submission : receives
  Course ||--o{ Quiz : has
  Quiz ||--o{ Question : contains
  Quiz ||--o{ ExamAttempt : attempted_by
  ExamAttempt ||--o| ExamResult : evaluated_as
  Course ||--o{ Certificate : completes
  User ||--o{ Notification : receives
  User ||--o{ LearningRecommendation : receives
```

Full entity definitions are in [docs/ER_DIAGRAM.md](docs/ER_DIAGRAM.md).

## Technology stack

- Backend: Python 3.12, Django 6.1, Django REST Framework 3.18
- Data: PostgreSQL (SQLite fallback for local development), Redis
- Background jobs: Celery and Celery beat
- AI and documents: scikit-learn TF-IDF, ReportLab PDF generation, Pillow
- Frontend: Django templates, vanilla JavaScript, GSAP, Chart.js, Three.js, React UMD
- Delivery: Gunicorn, WhiteNoise, Docker Compose, GitHub Actions

## Requirements

- Python 3.12 or newer
- pip 24 or newer
- Optional: Docker Desktop for containerized development and deployment
- Optional: PostgreSQL and Redis when not using SQLite or Docker Compose

## Installation

### Windows PowerShell

```powershell
cd Edu-Sphere
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

### macOS or Linux

```bash
cd Edu-Sphere
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Docker Compose

```bash
cd Edu-Sphere
docker compose up --build
docker compose exec web python manage.py migrate --noinput
docker compose exec web python manage.py collectstatic --noinput
docker compose exec web python manage.py seed_demo
```

## Environment variables

| Variable | Purpose | Development default |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Signing key for sessions, CSRF and media tokens | Random per process; set explicitly in production |
| `DJANGO_DEBUG` | Debug mode and static storage behavior | `1` |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts | `localhost,127.0.0.1,testserver` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins behind a proxy | empty |
| `DATABASE_URL` | PostgreSQL connection string | empty, uses SQLite |
| `CELERY_BROKER_URL` | Celery broker | `redis://localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Celery result store | `redis://localhost:6379/1` |
| `CELERY_TASK_ALWAYS_EAGER` | Run tasks synchronously | `0` |
| `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP delivery | console backend |
| `OPENAI_API_KEY`, `ENABLE_EXTERNAL_AI` | Optional external AI enrichment | empty and `0` |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` | HTTPS enforcement | `0` |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | Secure cookies | automatically on when `DJANGO_DEBUG=0` |
| `TRUST_X_FORWARDED_PROTO` | Trust reverse-proxy HTTPS headers | `0` |

## Demo accounts

Created by `python manage.py seed_demo`. The command is idempotent.

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@edusphere.local` | `EduSphere@2026` |
| Teacher | `teacher@edusphere.local` | `EduSphere@2026` |
| Student | `student@edusphere.local` | `EduSphere@2026` |
| Student | `student2@edusphere.local` | `EduSphere@2026` |

## Tests and quality checks

```bash
python manage.py check
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 1
python manage.py collectstatic --noinput
```

The suite contains 57 tests covering authentication, RBAC, API permissions, course enrollment, lesson progress, secure media, assignment validation and grading, exam evaluation and limits, certificates, AI recommendations and input-hardening regressions.

## REST API

Obtain a token:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username":"student@edusphere.local","password":"EduSphere@2026"}'
```

Use `Authorization: Token <token>` for authenticated endpoints.

| Endpoint | Description |
| --- | --- |
| `/api/` | Browsable API root |
| `/api/users/`, `/api/users/me/` | User administration and current profile |
| `/api/courses/`, `/api/enrollments/`, `/api/progress/` | Learning catalog and progress |
| `/api/assignments/`, `/api/submissions/` | Assignments and validated submissions |
| `/api/quizzes/`, `/api/attempts/`, `/api/results/` | Examinations and results |
| `/api/certificates/`, `/api/certificates/verify/` | Certificates and public verification |
| `/api/notifications/`, `/api/recommendations/` | Inbox and AI recommendations |
| `/api/ai/ask/`, `/api/ai/history/` | Assistant and history |
| `/api/analytics/` | Role-aware analytics |
| `/health/` | Database health check |

## Security model

- RBAC is enforced in Django decorators, DRF permissions and model-level course management checks.
- Role and verification fields are read-only for self-service updates; role changes are administrator-only and audited.
- Videos, submissions and documents are stored outside public media routes and served through expiring signed tokens.
- Uploads are validated for extension and size before persistence.
- Exam evaluation is transactional and rejects malformed answer payloads.
- Login redirects are host-validated to prevent open redirects.
- Production settings enable secure cookies, HTTPS redirect, HSTS and proxy header handling through environment flags.

## Project structure

```text
Edu-Sphere/
├── config/                 Settings, URLs, Celery and API router
├── apps/
│   ├── core/               Audit logs, permissions, middleware, seed command
│   ├── users/              Accounts, profiles and authentication
│   ├── courses/            Courses, lessons, progress and protected media
│   ├── assignments/        Assignments, submissions and grading
│   ├── exams/              Quizzes, attempts and objective evaluation
│   ├── ai/                 Recommender and assistant
│   ├── analytics/          Role-aware metrics
│   ├── certificates/       PDF issuance and verification
│   └── notifications/      Inbox, email tasks and reminders
├── templates/              Server-rendered premium UI
├── static/                 CSS, JavaScript and React chat widget
├── docs/                   Architecture, ER diagram and deployment guide
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── manage.py
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database ER diagram](docs/ER_DIAGRAM.md)
- [Deployment guide](docs/DEPLOYMENT.md)

## License

MIT License. Copyright (c) 2026 **N J Bala Manikantan**. See [LICENSE](LICENSE).
