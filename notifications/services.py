"""
Notification creation helper — the single function everyone calls.

Never raises. A failed notification must never break the primary action.
"""

import logging

from .models import Notification

logger = logging.getLogger(__name__)


def notify(recipient, verb, *, url="", target_type="", target_id="", actor=None):
    """
    Create one notification for `recipient`. Never raises.

    Arguments:
        recipient: a User instance.
        verb: short sentence shown in the dropdown.
        url: (optional) where to go when clicking.
        target_type / target_id: (optional) what object this is about.
        actor: (optional) unused in v1, reserved for future "who triggered this".

    Returns the created Notification, or None if creation failed.
    """
    try:
        return Notification.objects.create(
            recipient=recipient,
            verb=verb[:200],
            url=url[:500],
            target_type=target_type[:64],
            target_id=str(target_id)[:64],
        )
    except Exception:
        logger.exception(
            "Failed to create notification for user %s: %s",
            getattr(recipient, "pk", "?"), verb,
        )
        return None


def notify_many(recipients, verb, *, url="", target_type="", target_id=""):
    """
    Create one notification per recipient. Uses bulk_create for efficiency.
    Never raises.
    """
    try:
        Notification.objects.bulk_create([
            Notification(
                recipient=r,
                verb=verb[:200],
                url=url[:500],
                target_type=target_type[:64],
                target_id=str(target_id)[:64],
            )
            for r in recipients
        ])
    except Exception:
        logger.exception("Failed to bulk-create notifications: %s", verb)