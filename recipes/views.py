from django.contrib import messages
from django.contrib.auth.decorators import login_required  # swap for Member 1's helper (see note)
from django.core.paginator import Paginator
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from .choices import STATUS_APPROVED, STATUS_PENDING
from .forms import RecipeForm
from .models import Recipe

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

    is_owner = request.user.is_authenticated and recipe.author_id == request.user.id
    if recipe.status != STATUS_APPROVED and not (is_owner or request.user.is_staff):
        raise Http404("Recipe not found")

    # Atomic increment, then reload so the page shows the new count.
    Recipe.objects.filter(pk=recipe.pk).update(view_count=F("view_count") + 1)
    recipe.refresh_from_db(fields=["view_count"])

    context = {
        "recipe": recipe,
        "ingredients": recipe.ingredients.all(),
        "steps": recipe.steps.all(),
        "is_owner": is_owner,
        "is_saved": False,  # SavedRecipe arrives in Week 2; placeholder keeps the key stable.
    }
    return render(request, "recipes/recipe_detail.html", context)


@login_required
def recipe_create(request):
    """Logged-in users create a recipe. Author and status are set here, never from the form."""
    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES)
        if form.is_valid():
            recipe = form.save(commit=False)
            recipe.author = request.user
            recipe.status = STATUS_PENDING
            recipe.save()
            messages.success(request, "Recipe submitted. It will appear after admin approval.")
            return redirect("recipes:detail", slug=recipe.slug)
    else:
        form = RecipeForm()
    return render(request, "recipes/recipe_form.html", {"form": form})