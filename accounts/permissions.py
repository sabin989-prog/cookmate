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
- Logged-in users who are not allowed get a 403 (PermissionDenied).
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

__all__ = [
    "login_required",
    "staff_required",
    "owner_required",
    "StaffRequiredMixin",
    "OwnerRequiredMixin",
    "LoginRequiredMixin",
    "is_owner",
    "is_premium",
    "is_chef",
    "can_upload_video",
]


# --- Role helpers (STUBS) ---------------------------------------------------
# They return False until the real logic is added in Week 3 (premium payments
# and chef approval). Always call these helpers; never hard-code role checks.

def is_premium(user):
    """True when the user has an active premium subscription. (Stub: always False.)"""
    return False


def is_chef(user):
    """True when the user has an approved ChefProfile. (Stub: always False.)"""
    return False


def can_upload_video(user):
    """Week 3 formula: is_premium(user) or is_chef(user) or user.is_staff. (Stub: always False.)"""
    return False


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
