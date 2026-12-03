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
