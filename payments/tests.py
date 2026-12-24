from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.testing import TEST_TEMPLATES


@override_settings(TEMPLATES=TEST_TEMPLATES)
class UpgradePageTests(TestCase):
    def test_upgrade_url(self):
        self.assertEqual(reverse("payments:upgrade"), "/payments/upgrade/")

    def test_upgrade_page_loads_for_a_visitor(self):
        # Placeholder page: no payment yet, so anyone can look at the plan.
        response = self.client.get(reverse("payments:upgrade"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "30-day premium plan")
