from celery import shared_task

from apps.users.models import User
from .services import generate_recommendations


@shared_task(name="apps.ai.tasks.refresh_all_recommendations")
def refresh_all_recommendations():
    refreshed = 0
    for student in User.objects.filter(role=User.ROLE_STUDENT, is_active=True):
        generate_recommendations(student)
        refreshed += 1
    return f"Refreshed recommendations for {refreshed} learners"
