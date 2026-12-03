"""Validation for registration and password operations."""
from django.contrib.auth import get_user_model, password_validation
from rest_framework import serializers


class RegistrationSerializer(serializers.Serializer):
    """Validate the frontend registration fields."""
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirmed_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        """Reject duplicate addresses and mismatching or weak passwords."""
        email = attrs['email'].lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('Please check your input and try again.')
        if attrs['password'] != attrs['confirmed_password']:
            raise serializers.ValidationError('Please check your input and try again.')
        password_validation.validate_password(attrs['password'])
        attrs['email'] = email
        return attrs
