"""
Reusable access checks for every CookMate app.

Owner: Member 1. Other members import from here and never write their own checks.

    from accounts.permissions import (
        login_required, staff_required, owner_required,
        StaffRequiredMixin, OwnerRequiredMixin,
        is_owner, is_premium, is_chef, can_upload_video,
    )

Rules:
- Anonymous users are redirected to the login page (with ?next=).
- Logged-in users who are not allowed get a 403 (PermissionDenied), with ONE exception:
  a logged-in user who is not premium is sent to the upgrade page with a message,
  because that is something they can act on.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone

__all__ = [
    "login_required",
    "staff_required",
    "owner_required",
    "premium_required",
    "chef_required",
    "StaffRequiredMixin",
    "OwnerRequiredMixin",
    "PremiumRequiredMixin",
    "ChefRequiredMixin",
    "LoginRequiredMixin",
    "is_owner",
    "is_premium",
    "is_chef",
    "can_upload_video",
]


PREMIUM_MESSAGE = "This feature is for premium members. Upgrade to continue."
UPGRADE_URL_NAME = "payments:upgrade"


# --- Role helpers ---------------------------------------------------------
# The single place that decides who is premium, who is a chef and who may upload video.
# Always call these helpers; never hard-code role checks. Each is one small database query,
# asked afresh every time, so an expired subscription or a suspended chef is noticed at once.

def is_premium(user):
    """True when the user has a premium subscription that has not expired yet."""
    if not user.is_authenticated or user.pk is None:
        return False
    from payments.models import Subscription  # imported here because payments uses accounts too

    return Subscription.objects.filter(user=user, expires_at__gt=timezone.now()).exists()


def is_chef(user):
    """True only for an APPROVED chef. A pending or rejected application does not count."""
    if not user.is_authenticated or user.pk is None:
        return False
    from chefs.models import ChefProfile

    return ChefProfile.objects.filter(user=user, status=ChefProfile.Status.APPROVED).exists()


def can_upload_video(user):
    """Staff, premium members and approved chefs may upload videos. Everyone else uploads pictures and text."""
    if not user.is_authenticated:
        return False
    return bool(user.is_staff) or is_premium(user) or is_chef(user)


# --- Ownership --------------------------------------------------------------

def is_owner(user, obj, owner_field="author", allow_staff=False):
    """True if `user` owns `obj` (obj.<owner_field> == user). Anonymous users never own anything."""
    if not user.is_authenticated:
        return False
    if allow_staff and user.is_staff:
        return True
    return getattr(obj, owner_field) == user


# --- Function-based view decorators -----------------------------------------

def staff_required(view_func):
    """Only staff users. Anonymous -> login page, logged-in non-staff -> 403."""

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


def owner_required(model, owner_field="author", url_kwarg="slug", lookup_field="slug", allow_staff=False):
    """
    Only the owner of the object named in the URL.

        @owner_required(Recipe, owner_field="author", url_kwarg="slug", lookup_field="slug")
        def recipe_edit(request, slug): ...

    Missing object -> 404. Anonymous -> login page. Not the owner -> 403.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            obj = get_object_or_404(model, **{lookup_field: kwargs[url_kwarg]})
            if not is_owner(request.user, obj, owner_field, allow_staff):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def premium_required(view_func):
    """
    Only premium members. Anonymous -> login page. Logged in but not premium -> the upgrade page,
    with a message. Checks is_premium() on every request, so expiry takes effect immediately.
    """

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_premium(request.user):
            messages.info(request, PREMIUM_MESSAGE, fail_silently=True)
            return redirect(UPGRADE_URL_NAME)
        return view_func(request, *args, **kwargs)

    return _wrapped


def chef_required(view_func):
    """Only approved chefs. Anonymous -> login page, logged-in non-chef -> 403."""

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_chef(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


# --- Class-based view mixins -------------------------------------------------

class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Only staff users. Anonymous -> login page, logged-in non-staff -> 403."""

    def test_func(self):
        return self.request.user.is_staff


class OwnerRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Only the owner of the object returned by get_object().

        class RecipeUpdateView(OwnerRequiredMixin, UpdateView):
            owner_field = "author"
    """

    owner_field = "author"
    allow_staff = False

    def test_func(self):
        return is_owner(self.request.user, self.get_object(), self.owner_field, self.allow_staff)


class PremiumRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Only premium members. Logged-in non-premium users are sent to the upgrade page."""

    def test_func(self):
        return is_premium(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.info(self.request, PREMIUM_MESSAGE, fail_silently=True)
            return redirect(UPGRADE_URL_NAME)
        return super().handle_no_permission()


class ChefRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Only approved chefs. Anonymous -> login page, logged-in non-chef -> 403."""

    def test_func(self):
        return is_chef(self.request.user)