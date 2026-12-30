"""Render the payment pages with Member 3's REAL base.html. If the navbar or layout changes and breaks them, these fail."""
import unittest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
BASE_HTML = settings.BASE_DIR / "templates" / "base.html"


@unittest.skipUnless(BASE_HTML.exists(), "base.html is not on this branch yet")
class RealTemplatePaymentPageTests(TestCase):
    def test_upgrade_page_for_a_visitor(self):
        response = self.client.get(reverse("payments:upgrade"))
        self.assertContains(response, "premium plan")
        self.assertContains(response, "Log in to upgrade")

    def test_upgrade_page_for_a_logged_in_user(self):
        self.client.force_login(User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123"))
        self.assertContains(self.client.get(reverse("payments:upgrade")), reverse("payments:start"))

    def test_return_pages(self):
        for name in ("payments:esewa_success", "payments:esewa_failure"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)