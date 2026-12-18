from django.urls import path

from . import views

app_name = "recipes"

urlpatterns = [
    path("create/", views.recipe_create, name="create"),
    path("", views.recipe_list, name="list"),
    # "create/" must come BEFORE the slug route, or it would be read as a slug.
    path("<slug:slug>/", views.recipe_detail, name="detail"),
]