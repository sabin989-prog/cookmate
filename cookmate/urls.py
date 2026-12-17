from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.urls import include, path
from .views import home_placeholder


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home_placeholder, name="home"),
    path("recipes/", include("recipes.urls")),  # replaced by the discovery homepage
    path("accounts/", include("accounts.urls")),

]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
