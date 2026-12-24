from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from recipes.models import Recipe


def home(request):
    approved = Recipe.objects.filter(status="approved")
    context = {
        "recipes": approved.order_by("-id")[:8],   # latest
        # later: "popular": selectors.popular_recipes(), "in_season": selectors.season_recipes()
    }
    return render(request, "discovery/home.html", context)

PER_PAGE = 12


def search(request):
    query = request.GET.get("q", "").strip()
    location = request.GET.get("location", "")
    season = request.GET.get("season", "")

    location_choices = Recipe._meta.get_field("location").choices or []
    season_choices = Recipe._meta.get_field("season").choices or []

    recipes = Recipe.objects.filter(status="approved")

    if query:
        recipes = recipes.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(recipeingredient__name__icontains=query)
        ).distinct()

    if location in dict(location_choices):
        recipes = recipes.filter(location=location)
    else:
        location = ""

    if season in dict(season_choices):
        recipes = recipes.filter(season=season)
    else:
        season = ""

    page_obj = Paginator(recipes.order_by("-id"), PER_PAGE).get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    return render(request, "discovery/search.html", {
        "page_obj": page_obj,
        "query": query,
        "location": location,
        "season": season,
        "location_choices": location_choices,
        "season_choices": season_choices,
        "querystring": params.urlencode(),
    })


def saved(request):
    return render(request, "discovery/saved.html")


def uploads(request):
    return render(request, "discovery/uploads.html")