from django.urls import path

from . import views

app_name = "chefs"

urlpatterns = [
    path("", views.chef_list, name="list"),
    path("apply/", views.apply, name="apply"),
    path("<int:pk>/", views.chef_detail, name="detail"),
]