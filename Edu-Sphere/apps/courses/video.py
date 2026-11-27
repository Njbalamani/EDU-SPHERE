"""Signed, expiring access tokens for protected video and attachment resources."""

import time

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.signing import BadSignature, SignatureExpired, dumps, loads

SALT = "edusphere.secure.video"


def issue_media_token(lesson_id, user_id, ttl=3600):
    return dumps({"lesson": lesson_id, "user": user_id, "exp": int(time.time()) + ttl}, salt=SALT)


def issue_attachment_token(attachment_id, user_id, ttl=3600):
    return dumps(
        {"attachment": attachment_id, "user": user_id, "exp": int(time.time()) + ttl},
        salt=SALT + ".attachment",
    )


def read_attachment_token(token):
    try:
        payload = loads(token, salt=SALT + ".attachment", max_age=3600)
    except (BadSignature, SignatureExpired, ValueError):
        return None
    if int(payload.get("exp", 0)) < time.time():
        return None
    return payload


def read_media_token(token):
    try:
        payload = loads(token, salt=SALT, max_age=3600)
    except (BadSignature, SignatureExpired, ValueError):
        return None
    if int(payload.get("exp", 0)) < time.time():
        return None
    return payload


def validate_upload(filename, allowed):
    import os

    ext = os.path.splitext(filename)[1].lower()
    return ext in allowed


def storage_url(file_field):
    if not file_field:
        return ""
    try:
        return default_storage.url(file_field.name)
    except Exception:
        return file_field.url


def configured_max_upload_mb():
    return getattr(settings, "FILE_UPLOAD_MAX_MEMORY_SIZE", 5 * 1024 * 1024) // (1024 * 1024)
