"""URL routing for the Videoflix API."""

from django.contrib import admin
from django.urls import path
from videos.views import StreamView, ThumbnailView, VideoListView
from accounts.views import (
    ActivationView,
    LoginView,
    LogoutView,
    PasswordConfirmView,
    PasswordResetView,
    RefreshView,
    RegistrationView,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/register/', RegistrationView.as_view()),
    path('api/activate/<str:uid>/<str:token>/', ActivationView.as_view()),
    path('api/login/', LoginView.as_view()),
    path('api/token/refresh/', RefreshView.as_view()),
    path('api/logout/', LogoutView.as_view()),
    path('api/password_reset/', PasswordResetView.as_view()),
    path(
        'api/password_confirm/<str:uid>/<str:token>/',
        PasswordConfirmView.as_view(),
    ),
    path('api/video/', VideoListView.as_view()),
    path('api/video/<int:movie_id>/thumbnail/', ThumbnailView.as_view()),
    path(
        'api/video/<int:movie_id>/<str:resolution>/<str:filename>',
        StreamView.as_view(),
    ),
    path(
        'api/video/<int:movie_id>/<str:resolution>/<str:filename>/',
        StreamView.as_view(),
    ),
]
