"""Origin checks for state-changing frontend requests."""

from django.conf import settings
from django.http import JsonResponse


class ApiOriginMiddleware:
    """Reject unsafe API requests from untrusted browser origins."""

    def __init__(self, get_response):
        """Store the next middleware handler."""
        self.get_response = get_response

    def __call__(self, request):
        """Check origins for unsafe API requests before dispatch."""
        unsafe = request.method not in ('GET', 'HEAD', 'OPTIONS', 'TRACE')
        origin = request.headers.get('Origin')
        allowed = settings.CORS_ALLOWED_ORIGINS
        if (
            request.path.startswith('/api/')
            and unsafe
            and origin
            and origin not in allowed
        ):
            return JsonResponse({'detail': 'Origin not allowed.'}, status=403)
        return self.get_response(request)
