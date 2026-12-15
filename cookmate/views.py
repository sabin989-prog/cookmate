from django.http import HttpResponse


def home_placeholder(request):
    """Temporary home page so the skeleton runs. Member 3 replaces this in Week 1."""
    return HttpResponse("<h1>CookMate is running</h1><p>Project skeleton is ready.</p>")
