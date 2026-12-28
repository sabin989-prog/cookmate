from django.shortcuts import render
from .models import ChefProfile


def chef_list(request):
    chefs = (
        ChefProfile.objects
        .filter(status=ChefProfile.Status.APPROVED)
        .select_related("user", "user__profile")
    )
    return render(request, "chefs/chef_list.html", {"chefs": chefs})