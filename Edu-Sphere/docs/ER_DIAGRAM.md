# EduSphere database ER diagram

```mermaid
erDiagram
  User ||--o| StudentProfile : has
  User ||--o| TeacherProfile : has
  User ||--o{ Enrollment : enrolls
  User ||--o{ Submission : submits
  User ||--o{ ExamAttempt : starts
  User ||--o{ ExamResult : earns
  User ||--o{ Certificate : holds
  User ||--o{ Notification : receives
  User ||--o{ LearningRecommendation : receives
  User ||--o{ AIInteraction : requests
  User ||--o{ AuditLog : acts

  Course ||--o{ CourseModule : contains
  CourseModule ||--o{ Lesson : contains
  Lesson ||--o{ LessonAttachment : provides
  Course ||--o{ Enrollment : has
  Enrollment ||--o{ LessonProgress : tracks
  Lesson ||--o{ LessonProgress : measured_by
  Course ||--o{ Assignment : has
  CourseModule ||--o| Assignment : optional_grouping
  Lesson ||--o| Assignment : optional_context
  Assignment ||--o{ Submission : receives
  Course ||--o{ Quiz : has
  Quiz ||--o{ Question : contains
  Quiz ||--o{ ExamAttempt : attempted_by
  ExamAttempt ||--o| ExamResult : evaluated_as
  Course ||--o{ Certificate : completes
  Course ||--o{ LearningRecommendation : recommended

  User {
    bigint id PK
    string email UK
    string role
    datetime date_joined
  }
  StudentProfile {
    bigint id PK
    bigint user_id FK
    string student_id UK
    json interests
  }
  TeacherProfile {
    bigint id PK
    bigint user_id FK
    string teacher_id UK
    string department
  }
  Course {
    bigint id PK
    string slug UK
    string title
    string status
    bigint instructor_id FK
  }
  CourseModule {
    bigint id PK
    bigint course_id FK
    int order
  }
  Lesson {
    bigint id PK
    bigint module_id FK
    string slug
    string video_url
    string video_file
  }
  Enrollment {
    bigint id PK
    bigint student_id FK
    bigint course_id FK
    string status
  }
  LessonProgress {
    bigint id PK
    bigint enrollment_id FK
    bigint lesson_id FK
    bool completed
    int watched_seconds
  }
  Assignment {
    bigint id PK
    bigint course_id FK
    datetime due_date
    decimal max_points
  }
  Submission {
    bigint id PK
    bigint assignment_id FK
    bigint student_id FK
    decimal grade
    string status
  }
  Quiz {
    bigint id PK
    bigint course_id FK
    int duration_minutes
    int passing_score
    bool randomize_questions
  }
  Question {
    bigint id PK
    bigint quiz_id FK
    json options
    int correct_index
  }
  ExamAttempt {
    bigint id PK
    bigint quiz_id FK
    bigint student_id FK
    json answers
    datetime expires_at
  }
  ExamResult {
    bigint id PK
    bigint attempt_id FK
    decimal score
    decimal percentage
    bool passed
    json details
  }
  Certificate {
    bigint id PK
    bigint student_id FK
    bigint course_id FK
    string certificate_id UK
    string pdf
  }
  Notification {
    bigint id PK
    bigint recipient_id FK
    string category
    bool is_read
  }
  LearningRecommendation {
    bigint id PK
    bigint student_id FK
    string kind
    float score
  }
  AuditLog {
    bigint id PK
    bigint actor_id FK
    string action
    string summary
    json details
  }
```

## Integrity notes

- Enrollment is unique per `(student, course)`; lesson progress is unique per `(enrollment, lesson)`; a submission is unique per `(assignment, student)`.
- An `ExamResult` has a one-to-one relationship with its attempt and is written once when the attempt is submitted.
- Certificate IDs are unique public identifiers; verification never exposes another learner's private records.
- `AuditLog` captures actor, action, target, IP and JSON details for sensitive changes.
