from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from .forms import RegistrationForm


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
    redirect_authenticated_user = True
