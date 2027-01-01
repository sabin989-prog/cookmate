from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model

User = get_user_model()

# Create your tests here.
class SearchViewTests(TestCase):
    def test_search_page_loads(self):
        response = self.client.get(reverse("discovery:search"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("page_obj", response.context)

    def test_unknown_filter_values_are_ignored(self):
        response = self.client.get(reverse("discovery:search"), {"location": "nowhere", "season": "???"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["location"], "")

class AccountPagesTests(TestCase):
    def test_uploads_requires_login(self):
        response = self.client.get(reverse("discovery:uploads"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_saved_requires_login(self):
        response = self.client.get(reverse("discovery:saved"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

class ProfilePageTests(TestCase):
    def test_profile_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

class StaticPagesTests(TestCase):
    def test_upgrade_page_loads_for_visitor(self):
        response = self.client.get(reverse("payments:upgrade"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "30-day premium plan")

    def test_chef_list_shows_empty_state(self):
        response = self.client.get(reverse("chefs:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No chefs yet")

class UpgradePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("payer", password="pass12345")
        self.url = reverse("payments:upgrade")

    def test_visitor_sees_login_link(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Log in to upgrade")

    def test_logged_in_user_sees_pay_form(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, 'method="post"')
        self.assertContains(response, "Pay with eSewa")