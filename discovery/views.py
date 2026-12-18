from django.shortcuts import render
from recipes.models import Recipe

# Create your views here.
def home(request):
    recipes = Recipe.objects.filter(status="approved").order_by("-id")[:8]
    return render(request, "discovery/home.html", {"recipes": recipes})

def search(request):
    return render(request, "discovery/search.html", {"query": request.GET.get("q", "")})

def saved(request):
    return render(request, "discovery/saved.html")

def uploads(request):
    return render(request, "discovery/uploads.html")