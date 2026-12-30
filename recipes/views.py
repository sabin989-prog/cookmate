from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from accounts import permissions
from accounts.permissions import is_owner, login_required

from .choices import STATUS_APPROVED, STATUS_PENDING
from .forms import IngredientFormSet, RecipeForm, StepFormSet
from .models import Recipe
from .video_access import can_watch_video

RECIPES_PER_PAGE = 12


def recipe_list(request):
    """Approved recipes only, 12 per page."""
    queryset = Recipe.objects.filter(status=STATUS_APPROVED).select_related("author")
    paginator = Paginator(queryset, RECIPES_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "recipes/recipe_list.html", {"recipes": page_obj})


def recipe_detail(request, slug):
    """Pending/rejected recipes are visible only to the owner and staff."""
    recipe = get_object_or_404(Recipe.objects.select_related("author"), slug=slug)

    user_is_owner = is_owner(request.user, recipe)
    if recipe.status != STATUS_APPROVED and not (user_is_owner or request.user.is_staff):
        raise Http404("Recipe not found")

    # Atomic increment, then reload so the page shows the new count.
    Recipe.objects.filter(pk=recipe.pk).update(view_count=F("view_count") + 1)
    recipe.refresh_from_db(fields=["view_count"])

    context = {
        "recipe": recipe,
        "ingredients": recipe.ingredients.all(),
        "steps": recipe.steps.all(),
        "is_owner": user_is_owner,
        "is_saved": False,  # SavedRecipe arrives in Week 2; placeholder keeps the key stable.
        "can_watch_video": can_watch_video(request.user, recipe),
    }
    return render(request, "recipes/recipe_detail.html", context)


@login_required
def recipe_create(request):
    """Logged-in users create a recipe with ingredients and steps.

    Author and status are set here, never from the form. Steps are numbered
    1, 2, 3 in the order the rows were submitted.
    """
    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES, user=request.user)
        ingredient_formset = IngredientFormSet(request.POST, prefix="ingredients")
        step_formset = StepFormSet(request.POST, prefix="steps")

        # Validate all three so every error is shown at once.
        valid = all([form.is_valid(), ingredient_formset.is_valid(), step_formset.is_valid()])
        if valid:
            with transaction.atomic():
                recipe = form.save(commit=False)
                recipe.author = request.user
                recipe.status = STATUS_PENDING
                if not permissions.can_upload_video(request.user):
                    recipe.video = None  # safeguard: never store a video for users who may not upload one
                recipe.save()

                ingredient_formset.instance = recipe
                ingredient_formset.save()

                step_formset.instance = recipe
                for number, step in enumerate(step_formset.save(commit=False), start=1):
                    step.recipe = recipe
                    step.step_number = number
                    step.save()

            messages.success(request, "Recipe submitted. It will appear after admin approval.")
            return redirect("recipes:detail", slug=recipe.slug)
    else:
        form = RecipeForm(user=request.user)
        ingredient_formset = IngredientFormSet(prefix="ingredients")
        step_formset = StepFormSet(prefix="steps")

    context = {
        "form": form,
        "ingredient_formset": ingredient_formset,
        "step_formset": step_formset,
        "can_upload_video": form.can_video,
    }
    return render(request, "recipes/recipe_form.html", context)
