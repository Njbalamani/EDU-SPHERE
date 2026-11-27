"""Template helpers for EduSphere dashboards and course pages."""

from django import template

register = template.Library()


@register.filter
def get_item(mapping, key):
    if mapping is None:
        return None
    try:
        return mapping.get(key)
    except (AttributeError, TypeError):
        return None


@register.filter
def percent(value):
    try:
        return round(float(value))
    except (TypeError, ValueError):
        return 0
