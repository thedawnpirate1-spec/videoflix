"""API views for account registration and activation."""
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import RegistrationSerializer
from .utils import activation_token, get_token_user, queue_account_mail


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
        user = get_user_model().objects.create_user(data['email'], data['password'], is_active=False)
        queue_account_mail(user, 'activate')
        return Response({'user': {'id': user.pk, 'email': user.email}}, status=status.HTTP_201_CREATED)


class ActivationView(APIView):
    """Activate an account with the emailed single-use token."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, uid, token):
        """Activate only an inactive user with a valid token."""
        user = get_token_user(uid)
        if not user or user.is_active or not activation_token.check_token(user, token):
            return Response({'message': 'Invalid or expired activation link.'}, status=400)
        user.is_active = True
        user.save(update_fields=['is_active'])
        return Response({'message': 'Account successfully activated.'})


class LoginView(APIView):
    """Authenticate a user and issue HttpOnly JWT cookies."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Check credentials without disclosing which field was incorrect."""
        from django.contrib.auth import authenticate
        from .cookies import set_login_cookies
        user = authenticate(request, email=str(request.data.get('email', '')).lower(),
                            password=request.data.get('password', ''))
        if not user:
            return Response({'detail': 'Invalid credentials.'}, status=401)
        response = Response({'detail': 'Login successful', 'user': {'id': user.pk, 'username': user.email}})
        set_login_cookies(response, user)
        return response


class RefreshView(APIView):
    """Refresh an access cookie using a valid refresh cookie."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Reject missing, expired or blacklisted refresh tokens."""
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken
        from .cookies import set_token_cookie
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            return Response({'detail': 'Refresh token missing.'}, status=400)
        try:
            access = RefreshToken(raw_token).access_token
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
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken
        from .cookies import clear_token_cookies
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            return Response({'detail': 'Refresh token missing.'}, status=400)
        try:
            RefreshToken(raw_token).blacklist()
        except TokenError:
            return Response({'detail': 'Invalid refresh token.'}, status=401)
        response = Response({'detail': 'Logout successful! All tokens will be deleted. Refresh token is now invalid.'})
        clear_token_cookies(response)
        return response


class PasswordResetView(APIView):
    """Queue a password reset email without revealing account existence."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        """Respond identically for known and unknown email addresses."""
        from rest_framework import serializers
        field = serializers.EmailField()
        email = field.run_validation(request.data.get('email')).lower()
        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user:
            queue_account_mail(user, 'reset')
        return Response({'detail': 'An email has been sent to reset your password.'})


class PasswordConfirmView(APIView):
    """Set a new password using a single-use reset token."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, uid, token):
        """Validate the reset token and save the new password."""
        from django.contrib.auth.tokens import default_token_generator
        from .serializers import PasswordResetSerializer
        user = get_token_user(uid)
        if not user or not default_token_generator.check_token(user, token):
            return Response({'detail': 'Invalid or expired reset link.'}, status=400)
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        return Response({'detail': 'Your Password has been successfully reset.'})
