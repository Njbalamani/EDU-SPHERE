# EduSphere architecture

## System overview

```mermaid
flowchart LR
  subgraph Clients
    B[Browser: HTML, CSS, JS, GSAP, Chart.js, Three.js, React chat]
    A[REST/API clients]
  end

  subgraph Django[EduSphere Django application]
    V[Template views and dashboards]
    API[DRF viewsets and APIView]
    S[Domain services: AI, analytics, certificates, notifications, exam engine]
    M[Models: users, courses, assignments, exams, ai, certificates, notifications, audit]
  end

  subgraph Infrastructure
    PG[(PostgreSQL)]
    R[(Redis)]
    C[Celery workers + beat]
    FS[(Protected media and generated PDFs)]
    SMTP[Email provider]
  end

  B --> V
  A --> API
  V --> S
  API --> S
  S --> M
  M --> PG
  S --> C
  C --> R
  C --> SMTP
  S --> FS
```

## Request flow

1. Authentication uses Django sessions for pages and DRF tokens for APIs.
2. Role checks (`student`, `teacher`, `admin`) run in view decorators, DRF permissions and model-level `can_manage()` helpers.
3. Mutations write an `AuditLog` entry via middleware or explicit service calls.
4. Exam submissions are evaluated inside a database transaction with row locking, producing immutable `ExamResult` records.
5. AI recommendations are recomputed from lesson progress, graded submissions and exam topic mastery using TF-IDF/cosine similarity plus deterministic mastery analysis.
6. Uploaded videos/documents are stored outside the public media tree and served only through signed, expiring tokens after enrollment checks.

## Module map

| Module | Django app | Key service |
| --- | --- | --- |
| Users and roles | `apps/users` | `core.permissions.has_role` |
| Courses and video | `apps/courses` | `video.issue_media_token` |
| Assignments | `apps/assignments` | `GradeForm`, `services.notify` |
| Examinations | `apps/exams` | `services.evaluate_attempt` |
| AI assistant | `apps/ai` | `services.ask_assistant` |
| Analytics | `apps/analytics` | `services.compute_student_analytics` |
| Certificates | `apps/certificates` | `services.issue_certificate` |
| Notifications | `apps.notifications` | `tasks.send_notification_email` |
| Audit | `apps.core` | `AuditLogMiddleware` |

## Frontend approach

- Server-rendered Django templates provide fast, SEO-friendly pages and consistent role navigation.
- GSAP handles entrance motion; Chart.js renders live analytics; Three.js powers the ambient particle field.
- React (UMD) powers the interactive AI chat surface where local component state is valuable.
- No CSS framework is used; the design system lives in `static/css/main.css`.
