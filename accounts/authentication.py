"""JWT authentication using the access cookie."""

from rest_framework_simplejwt.authentication import JWTAuthentication


class CookieJWTAuthentication(JWTAuthentication):
    """Authenticate a request using its HttpOnly access cookie."""

    def authenticate(self, request):
        """Validate the cookie when present."""
        raw_token = request.COOKIES.get('access_token')
        if not raw_token:
            return None
        token = self.get_validated_token(raw_token)
        return self.get_user(token), token
