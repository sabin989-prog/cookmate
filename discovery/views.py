from django.shortcuts import render
from recipes.models import Recipe


def home(request):
    approved = Recipe.objects.filter(status="approved")
    context = {
        "recipes": approved.order_by("-id")[:8],   # latest
        # later: "popular": selectors.popular_recipes(), "in_season": selectors.season_recipes()
    }
    return render(request, "discovery/home.html", context)


def search(request):
    return render(request, "discovery/search.html", {"query": request.GET.get("q", "")})


def saved(request):
    return render(request, "discovery/saved.html")


def uploads(request):
    return render(request, "discovery/uploads.html")