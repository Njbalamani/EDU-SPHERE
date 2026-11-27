# EDU-SPHERE

A production-style learning management system created by **N J Bala Manikantan**. This repository contains the complete EduSphere Django application in the [`Edu-Sphere`](Edu-Sphere/README.md) folder.

EduSphere brings courses, video learning, assignments, timed examinations, AI recommendations, analytics, notifications and verifiable certificates into one role-based platform for students, teachers and administrators.

## Repository structure

```text
EDU-SPHERE/
├── .github/workflows/ci.yml    Automated checks for every push and pull request
├── Edu-Sphere/                 Complete Django application
│   ├── README.md               Full project documentation
│   ├── docs/                   Architecture, ER and deployment guides
│   └── manage.py               Django entry point
├── LICENSE                     MIT license
└── README.md                   This overview
```

## Feature overview

| Learner | Teacher | Administrator |
| --- | --- | --- |
| Enroll in courses and track lesson progress | Publish courses, modules and lessons | Manage all users and roles |
| Submit assignments and take timed exams | Grade submissions and give feedback | Monitor platform-wide analytics |
| Receive recommendations and certificates | Create quizzes and view class mastery | Audit sensitive actions and health |

## Architecture diagram

```mermaid
flowchart LR
  subgraph Presentation
    Web[Browser UI<br/>GSAP + Chart.js + Three.js + React]
    API[REST API client]
  end

  subgraph Application[Edu-Sphere Django app]
    Pages[Template views]
    DRF[Django REST Framework]
    Domain[Domain services<br/>AI, exams, analytics, certificates]
    Data[Models and RBAC]
  end

  subgraph Infrastructure
    DB[(PostgreSQL / SQLite)]
    Cache[(Redis)]
    Jobs[Celery workers + beat]
    Storage[(Protected media and PDFs)]
  end

  Web --> Pages
  API --> DRF
  Pages --> Domain
  DRF --> Domain
  Domain --> Data
  Data --> DB
  Domain --> Jobs
  Jobs --> Cache
  Domain --> Storage
```

## Learning workflow

```mermaid
flowchart TD
  A[Administrator creates accounts] --> B[Teacher publishes course]
  B --> C[Student enrolls]
  C --> D[Watch lessons and record progress]
  D --> E[AI suggests next best action]
  C --> F[Attempt assignments and exams]
  F --> G[Automatic evaluation and teacher feedback]
  G --> H[Live analytics update]
  H --> E
  D --> I{Course complete?}
  I -- Yes --> J[Certificate issued and verified]
  I -- No --> D
```

## Data model

```mermaid
erDiagram
  User ||--o{ Enrollment : enrolls
  User ||--o{ Submission : submits
  User ||--o{ ExamAttempt : starts
  User ||--o{ Certificate : holds
  Course ||--o{ CourseModule : contains
  CourseModule ||--o{ Lesson : contains
  Enrollment ||--o{ LessonProgress : tracks
  Course ||--o{ Assignment : has
  Assignment ||--o{ Submission : receives
  Course ||--o{ Quiz : has
  Quiz ||--o{ ExamAttempt : attempted_by
  ExamAttempt ||--o| ExamResult : evaluated_as
```

## Requirements and installation

- Python 3.12+
- pip 24+
- Optional: Docker Desktop, PostgreSQL and Redis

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

Open `http://127.0.0.1:8000/`. Demo accounts and environment settings are documented in the [project README](Edu-Sphere/README.md).

## Docker deployment

```bash
cd Edu-Sphere
docker compose up --build
docker compose exec web python manage.py migrate --noinput
docker compose exec web python manage.py collectstatic --noinput
```

## Quality checks

GitHub Actions runs Django checks, migration checks, tests and static collection on every push. To run locally:

```bash
cd Edu-Sphere
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 1
python manage.py collectstatic --noinput
```

## Documentation

- [Full project README](Edu-Sphere/README.md)
- [Architecture](Edu-Sphere/docs/ARCHITECTURE.md)
- [Database ER diagram](Edu-Sphere/docs/ER_DIAGRAM.md)
- [Deployment guide](Edu-Sphere/docs/DEPLOYMENT.md)

## License

MIT License. Copyright (c) 2026 **N J Bala Manikantan**. See [LICENSE](LICENSE).
