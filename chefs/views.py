from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from recipes.models import Recipe

from .forms import ChefApplicationForm
from .models import ChefProfile


def chef_list(request):
    chefs = (
        ChefProfile.objects
        .filter(status=ChefProfile.Status.APPROVED)
        .select_related("user", "user__profile")
    )
    return render(request, "chefs/chef_list.html", {"chefs": chefs})


def chef_detail(request, pk):
    chef = get_object_or_404(
        ChefProfile.objects.select_related("user", "user__profile"), pk=pk
    )
    # Same rule as recipes: unapproved profiles are visible only to the owner and staff
    if not chef.is_approved and not (request.user.is_staff or request.user == chef.user):
        raise Http404

    recipes = (
        Recipe.objects
        .filter(author=chef.user, status="approved")
        .select_related("author")
        .order_by("-id")[:6]
    )
    return render(request, "chefs/chef_detail.html", {"chef": chef, "recipes": recipes})


@login_required
def apply(request):
    profile = ChefProfile.objects.filter(user=request.user).first()

    if profile and profile.status != ChefProfile.Status.REJECTED:
        return render(request, "chefs/apply.html", {"profile": profile, "form": None})

    form = ChefApplicationForm(request.POST or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        application = form.save(commit=False)
        application.user = request.user
        application.status = ChefProfile.Status.PENDING
        application.rejection_reason = ""
        application.save()
        messages.success(request, "Application sent. An admin will review it.")
        return redirect("chefs:apply")

    return render(request, "chefs/apply.html", {"profile": profile, "form": form})