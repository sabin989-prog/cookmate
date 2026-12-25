"""
Helpers for saved recipes. Owner: Member 1.

    from accounts.saved import is_saved, saved_ids, saved_recipes_for

- is_saved(user, recipe)      -> True/False for one recipe (recipe detail page)
- saved_ids(user)             -> set of recipe ids the user saved (mark many cards with ONE query)
- saved_recipes_for(user)     -> approved recipes the user saved, newest save first (Saved page)
"""
from django.db.models import F

from recipes.choices import STATUS_APPROVED
from recipes.models import Recipe

from .models import SavedRecipe


def is_saved(user, recipe):
    """True if this user saved this recipe. Visitors never have saved recipes."""
    if not user.is_authenticated:
        return False
    return SavedRecipe.objects.filter(user=user, recipe=recipe).exists()


def saved_ids(user):
    """Ids of every recipe the user saved. In a template: {% if recipe.id in saved_ids %}."""
    if not user.is_authenticated:
        return set()
    return set(SavedRecipe.objects.filter(user=user).values_list("recipe_id", flat=True))


def saved_recipes_for(user):
    """Approved recipes the user saved, most recently saved first. A recipe that is no longer approved is hidden."""
    if not user.is_authenticated:
        return Recipe.objects.none()
    return (
        Recipe.objects.filter(saves__user=user, status=STATUS_APPROVED)
        .annotate(saved_at=F("saves__created_at"))
        .select_related("author")
        .order_by("-saved_at", "-id")
    )
