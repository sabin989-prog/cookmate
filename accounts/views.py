from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LoginForm, ProfileEditForm, RegistrationForm
from recipes.choices import STATUS_APPROVED
from recipes.models import Recipe

from .models import SavedRecipe, UserProfile
from .saved import saved_recipes_for


def register(request):
    """Create an account, log the new user in and send them to the home page."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Welcome to CookMate! Your account has been created.")
            return redirect(settings.LOGIN_REDIRECT_URL)
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


class CookMateLoginView(LoginView):
    """Django's login view with our template. Supports the ?next= parameter."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@login_required
def profile(request):
    """Show the logged-in user's profile (editing comes in Week 2)."""
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, "accounts/profile.html", {"profile": user_profile})


@login_required
def profile_edit(request):
    """Edit your own profile. The profile is always the logged-in user's, never chosen from the URL."""
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = ProfileEditForm(request.POST, request.FILES, instance=user_profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileEditForm(instance=user_profile)

    return render(request, "accounts/profile_edit.html", {"form": form, "profile": user_profile})


SAVED_PER_PAGE = 12


def _safe_next(request, fallback):
    """The page to return to after saving: the posted `next`, but only if it stays on this site."""
    target = request.POST.get("next", "")
    allowed = url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return target if target and allowed else fallback


@require_POST
def toggle_save(request, slug):
    """Save the recipe, or remove it if it is already saved. POST only."""
    recipe = get_object_or_404(Recipe, slug=slug)
    next_url = _safe_next(request, fallback=reverse("recipes:detail", args=[recipe.slug]))

    if not request.user.is_authenticated:
        return redirect_to_login(next_url)

    existing = SavedRecipe.objects.filter(user=request.user, recipe=recipe)
    if existing.exists():
        existing.delete()  # un-saving is always allowed, even if the recipe was un-approved since
        messages.info(request, f"Removed \u201c{recipe.title}\u201d from your saved recipes.")
    else:
        if recipe.status != STATUS_APPROVED:
            raise Http404("Recipe not found")  # only public recipes can be saved
        SavedRecipe.objects.get_or_create(user=request.user, recipe=recipe)
        messages.success(request, f"Saved \u201c{recipe.title}\u201d.")
    return redirect(next_url)


@login_required
def saved_recipes(request):
    """The logged-in user's saved recipes, 12 per page, using Member 3's layout."""
    page = Paginator(saved_recipes_for(request.user), SAVED_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "discovery/saved.html", {"recipes": page, "page_obj": page})
