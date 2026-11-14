"""
Public API for writing audit log entries.

Every signal receiver, every view that logs an event, every management
command should call `log()` — never `AuditLog.objects.create()` directly.
This centralizes the request-context extraction and error handling.
"""

import logging

from .context import get_current_request
from .models import AuditLog, AuditAction


logger = logging.getLogger(__name__)


def log(*, action, target_type="", target_id="", target_repr="",
        actor=None, metadata=None):
    """
    Write one audit log row. Never raises.

    Arguments are keyword-only — enforced by the `*`.
    Returns the created AuditLog or None if writing failed.

    `actor` resolution order:
      1. explicitly-passed `actor` argument
      2. request.user from the current request context (if authenticated)
      3. None (system action)
    """
    try:
        request = get_current_request()

        # Resolve actor
        if actor is None and request is not None:
            user = getattr(request, "user", None)
            if user is not None and getattr(user, "is_authenticated", False):
                actor = user

        # Extract client IP (respect X-Forwarded-For if behind a proxy)
        ip = None
        user_agent = ""
        if request is not None:
            xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
            if xff:
                ip = xff.split(",")[0].strip()
            else:
                ip = request.META.get("REMOTE_ADDR")
            user_agent = request.META.get("HTTP_USER_AGENT", "")[:255]

        # Validate action
        if not isinstance(action, str):
            # Allow enum members (TextChoices) — they subclass str
            action = str(action)

        entry = AuditLog.objects.create(
            actor=actor if (actor is not None and getattr(actor, "pk", None)) else None,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else "",
            target_repr=str(target_repr)[:255] if target_repr else "",
            metadata=metadata or {},
            ip_address=ip,
            user_agent=user_agent,
        )
        return entry

    except Exception:
        # Audit failure must NEVER break the primary action.
        # Log to the standard logger so you know it broke.
        logger.exception("Audit log write failed for action=%s target=%s:%s",
                         action, target_type, target_id)
        return None