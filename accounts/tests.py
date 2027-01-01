import re
import unittest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.views import View

from .models import UserProfile
from .testing import TEST_TEMPLATES
from .permissions import (
    OwnerRequiredMixin,
    StaffRequiredMixin,
    can_upload_video,
    is_chef,
    is_owner,
    is_premium,
    owner_required,
    staff_required,
)

User = get_user_model()

def home_url():
    """Where registration and login send the user (LOGIN_REDIRECT_URL in settings)."""
    return reverse(settings.LOGIN_REDIRECT_URL)


def after_logout_url():
    """Where logout sends the user (LOGOUT_REDIRECT_URL in settings)."""
    return reverse(settings.LOGOUT_REDIRECT_URL)


PASSWORD = "Str0ng-pass-123"
GOOD = {
    "username": "sita",
    "email": "Sita@Example.com",
    "password1": PASSWORD,
    "password2": PASSWORD,
}


@override_settings(TEMPLATES=TEST_TEMPLATES)
class PageTestCase(TestCase):
    """Base class: renders pages with the stand-in base.html."""


class RegistrationTests(PageTestCase):
    def test_page_loads(self):
        self.assertEqual(self.client.get(reverse("accounts:register")).status_code, 200)

    def test_register_creates_user_and_profile_and_logs_in(self):
        response = self.client.post(reverse("accounts:register"), GOOD)
        self.assertRedirects(response, home_url(), fetch_redirect_response=False)
        user = User.objects.get(username="sita")
        self.assertEqual(user.email, "sita@example.com")
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertIn("_auth_user_id", self.client.session)

    def test_password_mismatch_message(self):
        response = self.client.post(reverse("accounts:register"), dict(GOOD, password2="different"))
        self.assertContains(response, "The two passwords do not match.")
        self.assertFalse(User.objects.filter(username="sita").exists())

    def test_weak_password_rejected(self):
        response = self.client.post(
            reverse("accounts:register"), dict(GOOD, password1="12345678", password2="12345678")
        )
        self.assertContains(response, "too common")
        self.assertFalse(User.objects.filter(username="sita").exists())

    def test_duplicate_username_message(self):
        User.objects.create_user("sita", "other@example.com", PASSWORD)
        response = self.client.post(reverse("accounts:register"), GOOD)
        self.assertContains(response, "This username is already taken.")

    def test_duplicate_email_message(self):
        User.objects.create_user("someone", "sita@example.com", PASSWORD)
        response = self.client.post(reverse("accounts:register"), GOOD)
        self.assertContains(response, "An account with this email already exists.")

    def test_logged_in_user_is_redirected_away(self):
        self.client.post(reverse("accounts:register"), GOOD)
        response = self.client.get(reverse("accounts:register"))
        self.assertRedirects(response, home_url(), fetch_redirect_response=False)


class LoginLogoutTests(PageTestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)

    def test_login_page_loads(self):
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 200)

    def test_login_works(self):
        response = self.client.post(reverse("accounts:login"), {"username": "sita", "password": PASSWORD})
        self.assertRedirects(response, home_url(), fetch_redirect_response=False)
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_respects_next(self):
        response = self.client.post(
            reverse("accounts:login") + "?next=/admin/",
            {"username": "sita", "password": PASSWORD, "next": "/admin/"},
        )
        self.assertRedirects(response, "/admin/", fetch_redirect_response=False)

    def test_login_ignores_unsafe_next(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "sita", "password": PASSWORD, "next": "https://evil.example.com/"},
        )
        self.assertRedirects(response, home_url(), fetch_redirect_response=False)

    def test_wrong_password_message(self):
        response = self.client.post(reverse("accounts:login"), {"username": "sita", "password": "wrong"})
        self.assertContains(response, "The username or password is incorrect.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_post_logs_out_and_redirects_home(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, after_logout_url(), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_get_is_not_allowed(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)


class ProfilePageTests(PageTestCase):
    def test_anonymous_user_is_redirected_to_login(self):
        url = reverse("accounts:profile")
        response = self.client.get(url)
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={url}", fetch_redirect_response=False
        )

    def test_profile_shows_user_details(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        user.profile.bio = "I love cooking dal bhat."
        user.profile.save()
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "sita")
        self.assertContains(response, "sita@example.com")
        self.assertContains(response, "I love cooking dal bhat.")

    def test_profile_shows_initial_when_no_picture(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "avatar-placeholder")

    def test_profile_shows_picture_when_set(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        user.profile.profile_image = "profiles/sita.jpg"
        user.profile.save()
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "profiles/sita.jpg")
        self.assertNotContains(response, "avatar-placeholder")

    def test_profile_page_works_for_user_without_profile_record(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        user.profile.delete()
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)


class RoleHelperBasicsTests(SimpleTestCase):
    """The helpers never crash and never say yes for people who cannot have a role. Real data cases: test_roles.py."""

    def test_visitors_and_unsaved_users_have_no_roles(self):
        for user in (AnonymousUser(), User(username="x")):
            self.assertFalse(is_premium(user))
            self.assertFalse(is_chef(user))
            self.assertFalse(can_upload_video(user))


# --- Permission helpers --------------------------------------------------------

@owner_required(UserProfile, owner_field="user", url_kwarg="pk", lookup_field="pk")
def owner_view(request, pk):
    return HttpResponse("ok")


@owner_required(UserProfile, owner_field="user", url_kwarg="pk", lookup_field="pk", allow_staff=True)
def owner_or_staff_view(request, pk):
    return HttpResponse("ok")


@staff_required
def staff_view(request):
    return HttpResponse("ok")


class StaffMixinView(StaffRequiredMixin, View):
    def get(self, request):
        return HttpResponse("ok")


class OwnerMixinView(OwnerRequiredMixin, View):
    owner_field = "user"

    def get_object(self):
        return UserProfile.objects.get(pk=self.kwargs["pk"])

    def get(self, request, pk):
        return HttpResponse("ok")


class PermissionHelperTests(PageTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.alice = User.objects.create_user("alice", "a@example.com", PASSWORD)
        self.bob = User.objects.create_user("bob", "b@example.com", PASSWORD)
        self.staff = User.objects.create_user("staff", "s@example.com", PASSWORD, is_staff=True)

    def request_as(self, user):
        request = self.factory.get("/some/page/")
        request.user = user
        return request

    def assert_redirects_to_login(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))

    # is_owner
    def test_is_owner(self):
        profile = self.alice.profile
        self.assertTrue(is_owner(self.alice, profile, "user"))
        self.assertFalse(is_owner(self.bob, profile, "user"))
        self.assertFalse(is_owner(AnonymousUser(), profile, "user"))
        self.assertFalse(is_owner(self.staff, profile, "user"))
        self.assertTrue(is_owner(self.staff, profile, "user", allow_staff=True))

    # staff_required
    def test_staff_required_decorator(self):
        self.assert_redirects_to_login(staff_view(self.request_as(AnonymousUser())))
        with self.assertRaises(PermissionDenied):
            staff_view(self.request_as(self.alice))
        self.assertEqual(staff_view(self.request_as(self.staff)).status_code, 200)

    # owner_required
    def test_owner_required_decorator(self):
        pk = self.alice.profile.pk
        self.assert_redirects_to_login(owner_view(self.request_as(AnonymousUser()), pk=pk))
        with self.assertRaises(PermissionDenied):
            owner_view(self.request_as(self.bob), pk=pk)
        with self.assertRaises(PermissionDenied):
            owner_view(self.request_as(self.staff), pk=pk)
        self.assertEqual(owner_view(self.request_as(self.alice), pk=pk).status_code, 200)

    def test_owner_required_allow_staff(self):
        pk = self.alice.profile.pk
        self.assertEqual(owner_or_staff_view(self.request_as(self.staff), pk=pk).status_code, 200)
        with self.assertRaises(PermissionDenied):
            owner_or_staff_view(self.request_as(self.bob), pk=pk)

    def test_owner_required_missing_object_is_404(self):
        with self.assertRaises(Http404):
            owner_view(self.request_as(self.alice), pk=99999)

    # mixins
    def test_staff_mixin(self):
        view = StaffMixinView.as_view()
        self.assert_redirects_to_login(view(self.request_as(AnonymousUser())))
        with self.assertRaises(PermissionDenied):
            view(self.request_as(self.alice))
        self.assertEqual(view(self.request_as(self.staff)).status_code, 200)

    def test_owner_mixin(self):
        view = OwnerMixinView.as_view()
        pk = self.alice.profile.pk
        self.assert_redirects_to_login(view(self.request_as(AnonymousUser()), pk=pk))
        with self.assertRaises(PermissionDenied):
            view(self.request_as(self.bob), pk=pk)
        self.assertEqual(view(self.request_as(self.alice), pk=pk).status_code, 200)


# --- Contract with Member 3's base.html -----------------------------------------

BASE_HTML = settings.BASE_DIR / "templates" / "base.html"


class BaseTemplateContractTests(SimpleTestCase):
    @unittest.skipUnless(BASE_HTML.exists(), "Member 3's base.html is not on this branch yet")
    def test_base_html_has_the_blocks_account_templates_use(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        for block in ("title", "content"):
            self.assertRegex(text, r"{%\s*block\s+" + block + r"\s*%}", f"base.html needs a '{block}' block")


# --- UserProfile model -----------------------------------------------------------

class UserProfileModelTests(TestCase):
    def test_str(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.assertEqual(str(user.profile), "Profile of sita")

    def test_every_new_user_gets_exactly_one_profile(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        user.save()  # saving again must not create a second profile
        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)

    def test_superuser_gets_a_profile(self):
        admin = User.objects.create_superuser("root", "r@example.com", PASSWORD)
        self.assertTrue(UserProfile.objects.filter(user=admin).exists())

    def test_deleting_a_user_deletes_the_profile(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        user.delete()
        self.assertEqual(UserProfile.objects.count(), 0)

    def test_optional_fields_can_stay_empty(self):
        user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.assertFalse(user.profile.profile_image)
        self.assertEqual(user.profile.bio, "")