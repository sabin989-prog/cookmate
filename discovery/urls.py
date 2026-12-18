from django.urls import path
from . import views

app_name = "discovery"

urlpatterns = [
    path("", views.home, name="home"),
    path("search/", views.search, name="search"),
    path("saved/", views.saved, name="saved"),
    path("uploads/", views.uploads, name="uploads"),
]