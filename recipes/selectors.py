"""Read-only recipe queries for the homepage, search page and other apps (Member 2).

Other members call these instead of writing their own queries, so "approved only",
"popular" and "search" mean the same thing everywhere:

    from recipes.selectors import (
        approved_recipes, popular_recipes, top_recipe,
        popular_by_season, popular_by_location, search_recipes,
    )

Popularity = number of saves, with view_count as the tiebreaker (decision log).
When everything ties (even the timestamp), the higher id, i.e. the newer recipe, comes first.
Saves come from Member 1's SavedRecipe model (related_name "saves" on the recipe
foreign key). Until that exists, popularity falls back to view_count alone.
Every recipe returned has a .save_count attribute (0 when saves are not available).
"""
from django.db.models import Count, IntegerField, Q, Value

from .choices import STATUS_APPROVED
from .models import Recipe, RecipeIngredient

MAX_QUERY_LENGTH = 100
MAX_QUERY_WORDS = 10


def _has_saves_relation():
    """True once SavedRecipe adds a reverse relation named "saves" to Recipe."""
    return any(
        field.name == "saves"
        for field in Recipe._meta.get_fields()
        if field.auto_created and not field.concrete
    )


def _to_positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def approved_recipes():
    """Every public recipe. Pending and rejected recipes are never included."""
    return Recipe.objects.filter(status=STATUS_APPROVED).select_related("author")


def popular_recipes(queryset=None):
    """Most saved first, then most viewed, then newest. Pass a queryset to narrow it."""
    recipes = approved_recipes() if queryset is None else queryset
    if _has_saves_relation():
        return recipes.annotate(save_count=Count("saves", distinct=True)).order_by(
            "-save_count", "-view_count", "-created_at", "-pk"
        )
    return recipes.annotate(save_count=Value(0, output_field=IntegerField())).order_by(
        "-view_count", "-created_at", "-pk"
    )


def top_recipe():
    """The single most popular approved recipe, or None when there are none."""
    return popular_recipes().first()


def popular_by_season(season, limit=8):
    """Popular recipes of one season (exact match; "all_year" recipes are not mixed in)."""
    return popular_recipes(approved_recipes().filter(season=season))[:limit]


def popular_by_location(location, limit=8):
    return popular_recipes(approved_recipes().filter(location=location))[:limit]


def search_recipes(query=None, location=None, season=None, max_cooking_time=None, order="newest"):
    """Search approved recipes.

    query: every word must appear in the title, the description or an ingredient name
           (case-insensitive). Empty means no text filter.
    location / season: exact choice values; empty means no filter.
    max_cooking_time: minutes, inclusive; empty, zero or invalid means no filter.
    order: "newest" (default) or "popular".
    """
    recipes = approved_recipes()

    words = (query or "").strip()[:MAX_QUERY_LENGTH].split()[:MAX_QUERY_WORDS]
    for word in words:
        recipes = recipes.filter(
            Q(title__icontains=word)
            | Q(description__icontains=word)
            | Q(pk__in=RecipeIngredient.objects.filter(name__icontains=word).values("recipe_id"))
        )

    if location:
        recipes = recipes.filter(location=location)
    if season:
        recipes = recipes.filter(season=season)
    max_time = _to_positive_int(max_cooking_time)
    if max_time:
        recipes = recipes.filter(cooking_time__lte=max_time)

    if order == "popular":
        return popular_recipes(recipes)
    return recipes.order_by("-created_at", "-pk")
