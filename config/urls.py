"""URL routing for the Videoflix API."""
from django.contrib import admin
from django.urls import path
from accounts.views import ActivationView, LoginView, LogoutView, RefreshView, RegistrationView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/register/', RegistrationView.as_view()),
    path('api/activate/<str:uid>/<str:token>/', ActivationView.as_view()),
    path('api/login/', LoginView.as_view()),
    path('api/token/refresh/', RefreshView.as_view()),
    path('api/logout/', LogoutView.as_view()),
]
