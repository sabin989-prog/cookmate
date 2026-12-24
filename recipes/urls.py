from django.urls import path

from . import views, views_manage

app_name = "recipes"

urlpatterns = [
    path("", views.recipe_list, name="list"),
    # "create/" must come BEFORE the slug routes, or it would be read as a slug.
    path("create/", views.recipe_create, name="create"),
    path("<slug:slug>/", views.recipe_detail, name="detail"),
    path("<slug:slug>/edit/", views_manage.recipe_edit, name="edit"),
    path("<slug:slug>/delete/", views_manage.recipe_delete, name="delete"),
]
