"""User accounts and role-specific profiles."""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from apps.core.models import TimeStampedModel


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", User.ROLE_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("role") != User.ROLE_ADMIN:
            raise ValueError("Superusers must have the administrator role.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    ROLE_ADMIN = "admin"
    ROLE_TEACHER = "teacher"
    ROLE_STUDENT = "student"
    ROLE_CHOICES = [
        (ROLE_STUDENT, "Student"),
        (ROLE_TEACHER, "Teacher"),
        (ROLE_ADMIN, "Administrator"),
    ]

    username = None
    email = models.EmailField("Email address", unique=True)
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_STUDENT, db_index=True)
    phone = models.CharField(max_length=24, blank=True)
    bio = models.TextField(blank=True, max_length=1000)
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)
    is_verified = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]
    objects = UserManager()

    class Meta:
        ordering = ["-date_joined"]
        indexes = [models.Index(fields=["role", "is_active"])]

    def __str__(self):
        return f"{self.get_full_name() or self.email} <{self.email}>"

    @property
    def full_name(self):
        return self.get_full_name().strip() or self.email.split("@")[0]

    @property
    def is_student(self):
        return self.role == self.ROLE_STUDENT or self.is_superuser

    @property
    def is_teacher(self):
        return self.role in {self.ROLE_TEACHER, self.ROLE_ADMIN}

    @property
    def is_admin(self):
        return self.role == self.ROLE_ADMIN or self.is_superuser

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        if self.role == self.ROLE_ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)


class StudentProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    student_id = models.CharField(max_length=32, unique=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    grade_level = models.CharField(max_length=64, blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    address = models.TextField(blank=True)
    interests = models.JSONField(default=list, blank=True)
    learning_goal = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["student_id"]

    def __str__(self):
        return f"Student profile: {self.user.email}"

    def save(self, *args, **kwargs):
        if not self.student_id:
            self.student_id = f"ES-S{self.user_id:06d}" if self.user_id else "ES-SNEW"
        super().save(*args, **kwargs)


class TeacherProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="teacher_profile")
    teacher_id = models.CharField(max_length=32, unique=True, blank=True)
    department = models.CharField(max_length=120, blank=True)
    specialization = models.CharField(max_length=200, blank=True)
    qualifications = models.TextField(blank=True)
    years_experience = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["teacher_id"]

    def __str__(self):
        return f"Teacher profile: {self.user.email}"

    def save(self, *args, **kwargs):
        if not self.teacher_id:
            self.teacher_id = f"ES-T{self.user_id:06d}" if self.user_id else "ES-TNEW"
        super().save(*args, **kwargs)
