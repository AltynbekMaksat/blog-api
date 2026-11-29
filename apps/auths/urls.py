from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.auths.views import CustomTokenRefreshView, UserViewSet

router = SimpleRouter(trailing_slash=False)
router.register("users", UserViewSet, basename="users")

urlpatterns = [
    *router.urls,
    path("token/refresh", CustomTokenRefreshView.as_view(), name="token-refresh"),
]

