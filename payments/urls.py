from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("upgrade/", views.upgrade, name="upgrade"),
    path("start/", views.start_payment, name="start"),
    path("esewa/success/", views.esewa_success, name="esewa_success"),
    path("esewa/failure/", views.esewa_failure, name="esewa_failure"),
]