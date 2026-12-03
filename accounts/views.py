"""API views for account registration and activation."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .cookies import clear_token_cookies, set_login_cookies, set_token_cookie
from .serializers import PasswordResetSerializer, RegistrationSerializer
from .utils import (
    activation_token,
    get_token_user,
    queue_account_mail,
    valid_access_token,
)


class RegistrationView(APIView):
    """Register an inactive user and queue an activation email."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        """Create an account without exposing its activation token."""
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = get_user_model().objects.create_user(
            data['email'], data['password'], is_active=False
        )
        queue_account_mail(user, 'activate')
        body = {'user': {'id': user.pk, 'email': user.email}}
        return Response(body, status=status.HTTP_201_CREATED)


class ActivationView(APIView):
    """Activate an account with the emailed single-use token."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, uid, token):
        """Activate only an inactive user with a valid token."""
        user = get_token_user(uid)
        if (
            not user
            or user.is_active
            or not activation_token.check_token(user, token)
        ):
            return Response(
                {'message': 'Invalid activation link.'}, status=400
            )
        user.is_active = True
        user.save(update_fields=['is_active'])
        return Response({'message': 'Account successfully activated.'})


class LoginView(APIView):
    """Authenticate a user and issue HttpOnly JWT cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Check credentials without disclosing which field was incorrect."""
        email = str(request.data.get('email', '')).lower()
        user = authenticate(
            request, email=email, password=request.data.get('password', '')
        )
        if not user:
            return Response({'detail': 'Invalid credentials.'}, status=401)
        body = {'detail': 'Login successful'}
        body['user'] = {'id': user.pk, 'username': user.email}
        response = Response(body)
        set_login_cookies(response, user)
        return response


class RefreshView(APIView):
    """Refresh an access cookie using a valid refresh cookie."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Reject missing, expired or blacklisted refresh tokens."""
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            return Response({'detail': 'Refresh token missing.'}, status=400)
        try:
            access = valid_access_token(raw_token)
        except TokenError:
            return Response({'detail': 'Invalid refresh token.'}, status=401)
        response = Response({'detail': 'Token refreshed'})
        set_token_cookie(response, 'access_token', access)
        return response


class LogoutView(APIView):
    """Invalidate the refresh token and remove both cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Blacklist the refresh token and remove the browser cookies."""
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            return Response({'detail': 'Refresh token missing.'}, status=400)
        try:
            RefreshToken(raw_token).blacklist()
        except TokenError:
            return Response({'detail': 'Invalid refresh token.'}, status=401)
        detail = ('Logout successful! All tokens will be deleted. '
                  'Refresh token is now invalid.')
        response = Response({'detail': detail})
        clear_token_cookies(response)
        return response


class PasswordResetView(APIView):
    """Queue a password reset email without revealing account existence."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Respond identically for known and unknown email addresses."""
        email = serializers.EmailField().run_validation(
            request.data.get('email')
        )
        users = get_user_model().objects.filter(
            email__iexact=email, is_active=True
        )
        user = users.first()
        if user:
            queue_account_mail(user, 'reset')
        return Response(
            {'detail': 'An email has been sent to reset your password.'}
        )


class PasswordConfirmView(APIView):
    """Set a new password using a single-use reset token."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, uid, token):
        """Validate the reset token and save the new password."""
        user = get_token_user(uid)
        if not user or not default_token_generator.check_token(user, token):
            return Response(
                {'detail': 'Invalid or expired reset link.'}, status=400
            )
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        return Response(
            {'detail': 'Your Password has been successfully reset.'}
        )
