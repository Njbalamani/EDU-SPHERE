from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import StudentProfile, TeacherProfile, User


@receiver(post_save, sender=User)
def ensure_role_profile(sender, instance, created, **kwargs):
    if instance.role == User.ROLE_STUDENT:
        StudentProfile.objects.get_or_create(user=instance)
    elif instance.role in {User.ROLE_TEACHER, User.ROLE_ADMIN}:
        TeacherProfile.objects.get_or_create(user=instance)
