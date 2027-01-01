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

    def test_return_pages_ask_visitors_to_log_in(self):
        for name in ("payments:esewa_success", "payments:esewa_failure"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertTrue(response["Location"].startswith(reverse("accounts:login")), name)

    def test_failure_page_for_a_logged_in_user_with_no_payment(self):
        self.client.force_login(User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123"))
        self.assertContains(self.client.get(reverse("payments:esewa_failure")), "not completed")

    def test_success_page_with_unreadable_data(self):
        self.client.force_login(User.objects.create_user("sita", "sita@example.com", "Str0ng-pass-123"))
        response = self.client.get(reverse("payments:esewa_success"), {"data": "garbage"})
        self.assertContains(response, "could not read this payment", status_code=400)