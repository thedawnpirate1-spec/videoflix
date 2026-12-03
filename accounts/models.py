"""Email-based user model for Videoflix."""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Create users who authenticate with their email address."""

    def create_user(self, email, password=None, **extra_fields):
        """Create a user with a normalized email and hashed password."""
        if not email:
            raise ValueError('An email address is required.')
        user = self.model(
            email=self.normalize_email(email).lower(), **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """Create an active staff administrator."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        if not extra_fields['is_staff'] or not extra_fields['is_superuser']:
            raise ValueError(
                'A superuser must have staff and superuser status.'
            )
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Store a unique email address instead of a username."""

    username = None
    email = models.EmailField(unique=True)
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []
    objects = UserManager()
