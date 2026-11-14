"""
Thread-local storage for the current request.

Signals fire in deeply-nested call stacks where threading.local is the
only clean way to reach the request. Each request sets/clears this at
the outer middleware boundary.
"""

import threading


_state = threading.local()


def set_current_request(request):
    _state.request = request


def get_current_request():
    return getattr(_state, "request", None)


def clear_current_request():
    if hasattr(_state, "request"):
        del _state.request