from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import ChefApplicationForm
from .models import ChefProfile


def chef_list(request):
    chefs = (
        ChefProfile.objects
        .filter(status=ChefProfile.Status.APPROVED)
        .select_related("user", "user__profile")
    )
    return render(request, "chefs/chef_list.html", {"chefs": chefs})


@login_required
def apply(request):
    profile = ChefProfile.objects.filter(user=request.user).first()

    # Pending or approved: show the status, never a second form
    if profile and profile.status != ChefProfile.Status.REJECTED:
        return render(request, "chefs/apply.html", {"profile": profile, "form": None})

    # New applicant, or a rejected one resubmitting the same record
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