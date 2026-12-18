from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("recipes/", include("recipes.urls")),
    path("accounts/", include("accounts.urls")),
    path("chefs/", include("chefs.urls")),
    path("payments/", include("payments.urls")),
    path("", include("discovery.urls")),  # discovery homepage replaces home_placeholder
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)