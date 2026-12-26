from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .permissions import PREMIUM_MESSAGE
from .testing import TEST_TEMPLATES

User = get_user_model()
PASSWORD = "Str0ng-pass-123"

PREMIUM_URLS = ["/premium/", "/premium-class/"]
CHEF_URLS = ["/chef/", "/chef-class/"]


def messages_of(response):
    return [str(m) for m in response.wsgi_request._messages]


@override_settings(ROOT_URLCONF="accounts.urls_for_tests", TEMPLATES=TEST_TEMPLATES)
class PremiumGateTests(TestCase):
    """Works for both the decorator (/premium/) and the class-based mixin (/premium-class/)."""

    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)

    def test_visitor_is_sent_to_login_and_comes_back_after(self):
        for url in PREMIUM_URLS:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith(reverse("accounts:login")), url)
            self.assertIn(f"next={url}", response["Location"])

    def test_logged_in_non_premium_user_is_sent_to_the_upgrade_page_with_a_message(self):
        for url in PREMIUM_URLS:
            client = Client()  # fresh session: an unseen message from the first URL must not pile up
            client.force_login(self.user)
            response = client.get(url)
            self.assertRedirects(response, reverse("payments:upgrade"), fetch_redirect_response=False)
            self.assertEqual(messages_of(response), [PREMIUM_MESSAGE])

    def test_premium_user_gets_in(self):
        self.client.force_login(self.user)
        with mock.patch("accounts.permissions.is_premium", return_value=True):
            for url in PREMIUM_URLS:
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, url)
                self.assertContains(response, "premium ok")

    def test_staff_without_premium_is_not_let_in_automatically(self):
        staff = User.objects.create_user("admin1", "a@example.com", PASSWORD, is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/premium/").status_code, 302)

    def test_access_is_checked_on_every_request(self):
        """When premium expires, the very next request is refused."""
        self.client.force_login(self.user)
        with mock.patch("accounts.permissions.is_premium", return_value=True):
            self.assertEqual(self.client.get("/premium/").status_code, 200)
        self.assertEqual(self.client.get("/premium/").status_code, 302)

    def test_stub_means_nobody_is_premium_yet(self):
        """Until Week 3 the real check is a stub, so everyone is sent to the upgrade page."""
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/premium/").status_code, 302)


@override_settings(ROOT_URLCONF="accounts.urls_for_tests", TEMPLATES=TEST_TEMPLATES)
class ChefGateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)

    def test_visitor_is_sent_to_login(self):
        for url in CHEF_URLS:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith(reverse("accounts:login")), url)

    def test_logged_in_non_chef_gets_403(self):
        self.client.force_login(self.user)
        for url in CHEF_URLS:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_chef_gets_in(self):
        self.client.force_login(self.user)
        with mock.patch("accounts.permissions.is_chef", return_value=True):
            for url in CHEF_URLS:
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, url)
                self.assertContains(response, "chef ok")

    def test_a_premium_user_is_not_a_chef(self):
        self.client.force_login(self.user)
        with mock.patch("accounts.permissions.is_premium", return_value=True):
            self.assertEqual(self.client.get("/chef/").status_code, 403)

    def test_a_chef_is_not_automatically_premium(self):
        self.client.force_login(self.user)
        with mock.patch("accounts.permissions.is_chef", return_value=True):
            self.assertEqual(self.client.get("/premium/").status_code, 302)

    def test_stub_means_nobody_is_a_chef_yet(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/chef/").status_code, 403)
