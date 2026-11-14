"""
Middleware that exposes the current request via audit.context.

Must be placed AFTER AuthenticationMiddleware (so request.user is populated)
and BEFORE any view or middleware that might trigger auditable actions.
"""

from .context import set_current_request, clear_current_request


class AuditContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        set_current_request(request)
        try:
            return self.get_response(request)
        finally:
            # Important: always clear, even if the view raises. Otherwise
            # a stale request sits in thread-local until the next request
            # on that thread — and signals would attribute the wrong IP.
            clear_current_request()