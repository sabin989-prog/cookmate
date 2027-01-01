"""
Access rules for the real site, checked in one place.

For each page: what a visitor, a normal user, the recipe's owner and a staff user get.
If someone adds a page and forgets to protect it, or removes a protection, a test here fails.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from recipes.choices import STATUS_APPROVED, STATUS_PENDING
from recipes.models import Recipe

from .testing import TEST_TEMPLATES

User = get_user_model()
PASSWORD = "Str0ng-pass-123"


def make_recipe(author, title, status):
    return Recipe.objects.create(
        title=title, description="Tasty", cooking_time=30, location="kathmandu",
        season="all_year", author=author, status=status,
    )


@override_settings(TEMPLATES=TEST_TEMPLATES)
class AccessRuleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner", "owner@example.com", PASSWORD)
        cls.other = User.objects.create_user("other", "other@example.com", PASSWORD)
        cls.staff = User.objects.create_user("staff", "staff@example.com", PASSWORD, is_staff=True)
        cls.approved = make_recipe(cls.owner, "Approved Momo", STATUS_APPROVED)
        cls.pending = make_recipe(cls.owner, "Pending Dal", STATUS_PENDING)

    def get(self, url, user=None):
        self.client.logout()
        if user:
            self.client.force_login(user)
        return self.client.get(url)

    def assertRedirectsToLogin(self, response, url):
        self.assertEqual(response.status_code, 302, url)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")), f"{url} -> {response['Location']}")

    # --- open to everyone ---------------------------------------------------------
    def test_public_pages_are_open_to_visitors(self):
        public = [
            reverse("discovery:home"), reverse("discovery:search"), reverse("recipes:list"),
            reverse("recipes:detail", args=[self.approved.slug]),
            reverse("payments:upgrade"), reverse("chefs:list"),
            reverse("accounts:login"), reverse("accounts:register"), reverse("accounts:password_reset"),
        ]
        for url in public:
            self.assertEqual(self.get(url).status_code, 200, url)

    # --- login required ---------------------------------------------------------------
    LOGIN_REQUIRED = [
        "accounts:profile", "accounts:profile_edit", "accounts:saved",
        "recipes:create", "discovery:uploads", "discovery:saved",
    ]

    def test_visitors_are_sent_to_login_for_member_pages(self):
        for name in self.LOGIN_REQUIRED:
            url = reverse(name)
            self.assertRedirectsToLogin(self.get(url), url)

    def test_logged_in_users_can_open_member_pages(self):
        for name in self.LOGIN_REQUIRED:
            url = reverse(name)
            self.assertEqual(self.get(url, self.other).status_code, 200, url)

    # --- POST only ----------------------------------------------------------------------
    def test_actions_that_change_data_refuse_get(self):
        for url in (reverse("accounts:logout"), reverse("accounts:toggle_save", args=[self.approved.slug])):
            self.assertEqual(self.get(url, self.other).status_code, 405, url)

    # --- recipe visibility -------------------------------------------------------------------
    def test_unapproved_recipe_is_hidden_from_everyone_but_owner_and_staff(self):
        url = reverse("recipes:detail", args=[self.pending.slug])
        self.assertEqual(self.get(url).status_code, 404)
        self.assertEqual(self.get(url, self.other).status_code, 404)
        self.assertEqual(self.get(url, self.owner).status_code, 200)
        self.assertEqual(self.get(url, self.staff).status_code, 200)

    def test_unapproved_recipe_is_not_listed_publicly(self):
        for url in (reverse("recipes:list"), reverse("discovery:search") + "?q=Pending"):
            self.assertNotContains(self.get(url), "Pending Dal")

    # --- owner only ---------------------------------------------------------------------------
    def test_only_the_owner_can_edit_or_delete_a_recipe(self):
        for name in ("recipes:edit", "recipes:delete"):
            url = reverse(name, args=[self.approved.slug])
            self.assertRedirectsToLogin(self.get(url), url)
            self.assertEqual(self.get(url, self.other).status_code, 403, url)
            self.assertEqual(self.get(url, self.staff).status_code, 403, f"{url} (staff is not the owner)")
            self.assertEqual(self.get(url, self.owner).status_code, 200, url)

    def test_a_non_owner_cannot_change_or_delete_a_recipe_by_posting(self):
        self.client.force_login(self.other)
        self.client.post(reverse("recipes:delete", args=[self.approved.slug]))
        self.assertTrue(Recipe.objects.filter(pk=self.approved.pk).exists())

    # --- staff only ------------------------------------------------------------------------------
    def test_admin_is_for_staff_only(self):
        url = "/admin/"
        for user in (None, self.other):
            response = self.get(url, user)
            self.assertEqual(response.status_code, 302, user)
            self.assertIn("/admin/login/", response["Location"])
        self.assertEqual(self.get(url, self.staff).status_code, 200)

    # --- roles ---------------------------------------------------------------------------------
    def test_ordinary_users_are_neither_premium_nor_chef_and_cannot_upload_video(self):
        from .permissions import can_upload_video, is_chef, is_premium

        for user in (self.owner, self.other):
            self.assertFalse(is_premium(user))
            self.assertFalse(is_chef(user))
            self.assertFalse(can_upload_video(user))

    def test_staff_may_upload_video_without_being_premium_or_chef(self):
        from .permissions import can_upload_video, is_chef, is_premium

        self.assertTrue(can_upload_video(self.staff))
        self.assertFalse(is_premium(self.staff))
        self.assertFalse(is_chef(self.staff))