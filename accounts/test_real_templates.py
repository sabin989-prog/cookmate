"""
Render the account pages with Member 3's REAL base.html (no stand-in).
If someone renames a block or breaks the navbar, these tests fail.
"""
import unittest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
BASE_HTML = settings.BASE_DIR / "templates" / "base.html"


@unittest.skipUnless(BASE_HTML.exists(), "base.html is not on this branch yet")
class RealBaseTemplateRenderTests(TestCase):
    def test_register_login_and_reset_pages_render(self):
        self.assertContains(self.client.get(reverse("accounts:register")), "Create your account")
        self.assertContains(self.client.get(reverse("accounts:login")), "Log in")
        self.assertContains(self.client.get(reverse("accounts:password_reset")), "Forgot your password?")

    def test_profile_page_renders_for_logged_in_user(self):
        user = User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123")
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("accounts:profile")), "sita@example.com")

    def test_profile_edit_page_renders_for_logged_in_user(self):
        user = User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123")
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("accounts:profile_edit")), "Edit your profile")

    def test_saved_page_renders_with_real_templates(self):
        user = User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123")
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:saved"))
        self.assertContains(response, "Saved recipes")
        self.assertContains(response, "Nothing saved yet")

    def test_page_title_is_not_doubled(self):
        for name in ("accounts:register", "accounts:login", "accounts:password_reset"):
            self.assertNotContains(self.client.get(reverse(name)), "| CookMate | CookMate")
