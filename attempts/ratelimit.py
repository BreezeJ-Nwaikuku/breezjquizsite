"""
Simple cache-based rate limiter for the waiting-room status endpoint.

Uses Django's cache framework to count requests per session key per window.
No external dependency — just uses `django.core.cache`.
"""

import time
from functools import wraps

from django.core.cache import cache
from django.http import JsonResponse


def rate_limit(key_prefix, max_requests, window_seconds, retry_after=None):
    """
    Decorator factory: limit a view to `max_requests` per `window_seconds`
    per session (or per IP for anonymous users).

    Usage:
        @rate_limit("waiting_status", max_requests=60, window_seconds=60)
        def my_view(request): ...
    """
    if retry_after is None:
        retry_after = window_seconds

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            # Identify the caller — session key for authenticated, IP for anon
            if request.user.is_authenticated:
                ident = f"u:{request.user.pk}"
            else:
                ident = f"s:{request.session.session_key or request.META.get('REMOTE_ADDR', '')}"

            cache_key = f"ratelimit:{key_prefix}:{ident}"

            # Increment and get count
            try:
                count = cache.incr(cache_key)
            except ValueError:
                # Key doesn't exist yet
                cache.set(cache_key, 1, timeout=window_seconds)
                count = 1

            if count > max_requests:
                return JsonResponse(
                    {
                        "error": "rate_limited",
                        "detail": f"Too many requests. Max {max_requests} per {window_seconds}s.",
                    },
                    status=429,
                    headers={"Retry-After": str(retry_after)},
                )

            return view_func(request, *args, **kwargs)

        return wrapped
    return decorator