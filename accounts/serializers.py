"""Validation for registration and password operations."""

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


class RegistrationSerializer(serializers.Serializer):
    """Validate the frontend registration fields."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirmed_password = serializers.CharField(
        write_only=True, trim_whitespace=False
    )

    def validate(self, attrs):
        """Reject duplicate addresses and mismatching or weak passwords."""
        email = attrs['email'].lower()
        users = get_user_model().objects.filter(email__iexact=email)
        duplicate = users.exists()
        if duplicate or attrs['password'] != attrs['confirmed_password']:
            raise serializers.ValidationError('Please check your input.')
        try:
            password_validation.validate_password(attrs['password'])
        except DjangoValidationError as error:
            message = 'Please check your input.'
            raise serializers.ValidationError(message) from error
        attrs['email'] = email
        return attrs


class PasswordResetSerializer(serializers.Serializer):
    """Validate the password reset confirmation fields."""

    new_password = serializers.CharField(trim_whitespace=False)
    confirm_password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        """Require matching passwords that pass Django's validators."""
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError('Passwords do not match.')
        try:
            password_validation.validate_password(attrs['new_password'])
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return attrs
