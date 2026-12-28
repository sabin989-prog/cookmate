"""Role tests for recipes (Member 2, Week 3 Day 1): regular, premium, expired, chef, admin, visitor.

STUB PHASE. Member 1's role helpers still return False, so real premium and chef users
cannot exist yet. Until they do, these tests give each user a role and replace
accounts.permissions.can_upload_video with the rule from the plan:

    can_upload_video = premium or chef or staff        (expired premium: no)

When Member 1 pushes the real helpers (Week 3 Day 3) and the video rule is wired (Day 4):
  1. change make_user() to create a Subscription / ChefProfile instead of recording a role;
  2. delete the patch in RolesBase.setUp();
  3. turn the skipped tests at the bottom into real tests.
The expectations below do not change.
"""
import os
import shutil
import tempfile
from unittest import mock, skip

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import Recipe, RecipeIngredient, RecipeStep
from .test_manage import build_edit_payload
from .test_video import MP4_HEADER, create_payload, make_video
from .tests import make_recipe

User = get_user_model()

ROLES = ("regular", "premium", "expired", "chef", "admin")
EVERYONE = ("visitor",) + ROLES
CAN_UPLOAD_VIDEO = {"premium", "chef", "admin"}  # expired premium cannot upload new videos

_role_of = {}  # user pk -> role (stub phase only)


def make_user(role):
    """STUB PHASE: record the role. Later: create the Subscription / ChefProfile here."""
    user = User.objects.create_user(
        f"{role}_user", password="pw", is_staff=(role == "admin"), is_superuser=(role == "admin"))
    _role_of[user.pk] = role
    return user


def stub_phase_can_upload_video(user):
    return _role_of.get(user.pk) in CAN_UPLOAD_VIDEO


class RolesBase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        _role_of.clear()
        patcher = mock.patch("accounts.permissions.can_upload_video", side_effect=stub_phase_can_upload_video)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.users = {role: make_user(role) for role in ROLES}
        self.author = User.objects.create_user("author", password="pw")  # an ordinary recipe owner

    def client_for(self, role):
        client = Client()
        if role != "visitor":
            client.force_login(self.users[role])
        return client


class BrowseAndVisibilityTests(RolesBase):
    def setUp(self):
        super().setUp()
        self.approved = make_recipe(self.author, "Public One", STATUS_APPROVED)
        self.pending = make_recipe(self.author, "Pending One", STATUS_PENDING)
        self.rejected = make_recipe(self.author, "Rejected One", STATUS_REJECTED)

    def test_every_role_sees_only_approved_recipes_in_the_list(self):
        for role in EVERYONE:
            with self.subTest(role=role):
                recipes = self.client_for(role).get(reverse("recipes:list")).context["recipes"]
                self.assertEqual([r.title for r in recipes], ["Public One"])

    def test_every_role_can_open_an_approved_recipe(self):
        for role in EVERYONE:
            with self.subTest(role=role):
                response = self.client_for(role).get(reverse("recipes:detail", args=[self.approved.slug]))
                self.assertEqual(response.status_code, 200)

    def test_pending_and_rejected_recipes_are_hidden_from_everyone_except_the_owner_and_admin(self):
        for recipe in (self.pending, self.rejected):
            url = reverse("recipes:detail", args=[recipe.slug])
            for role in EVERYONE:
                with self.subTest(role=role, recipe=recipe.title):
                    expected = 200 if role == "admin" else 404
                    self.assertEqual(self.client_for(role).get(url).status_code, expected)
            owner = Client()
            owner.force_login(self.author)
            self.assertEqual(owner.get(url).status_code, 200)


class CreateRecipeTests(RolesBase):
    url = property(lambda self: reverse("recipes:create"))

    def test_visitor_is_sent_to_the_login_page(self):
        response = self.client_for("visitor").get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_every_logged_in_role_can_open_the_create_page(self):
        for role in ROLES:
            with self.subTest(role=role):
                self.assertEqual(self.client_for(role).get(self.url).status_code, 200)

    def test_every_role_creates_a_pending_recipe_never_an_approved_one(self):
        for role in ROLES:
            with self.subTest(role=role):
                self.client_for(role).post(self.url, create_payload(title=f"{role} recipe", status="approved"))
                recipe = Recipe.objects.get(title=f"{role} recipe")
                self.assertEqual(recipe.status, STATUS_PENDING)  # premium, chef and admin recipes are moderated too
                self.assertEqual(recipe.author, self.users[role])

    def test_pending_recipe_stays_private_until_an_admin_approves_it(self):
        self.client_for("chef").post(self.url, create_payload(title="Chef dish"))
        recipe = Recipe.objects.get(title="Chef dish")
        public = self.client_for("visitor").get(reverse("recipes:list")).context["recipes"]
        self.assertNotIn(recipe, list(public))
        self.client_for("admin").post(
            reverse("admin:recipes_recipe_changelist"),
            {"action": "approve_recipes", "_selected_action": [recipe.pk]}, follow=True)
        public = self.client_for("visitor").get(reverse("recipes:list")).context["recipes"]
        self.assertIn(recipe, list(public))

    def test_video_field_appears_only_for_roles_allowed_to_upload(self):
        for role in ROLES:
            with self.subTest(role=role):
                response = self.client_for(role).get(self.url)
                self.assertEqual('name="video"' in response.content.decode(), role in CAN_UPLOAD_VIDEO)

    def test_video_upload_matrix(self):
        for role in ROLES:
            with self.subTest(role=role):
                response = self.client_for(role).post(
                    self.url, create_payload(title=f"{role} video", video=make_video()))
                saved = Recipe.objects.filter(title=f"{role} video").first()
                if role in CAN_UPLOAD_VIDEO:
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(saved.video.name.startswith("recipes/videos/"))
                else:
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, "available to premium members and chefs")
                    self.assertIsNone(saved)


class EditDeleteAndOwnershipTests(RolesBase):
    def setUp(self):
        super().setUp()
        self.recipe = make_recipe(self.author, "Owned Recipe", STATUS_APPROVED)
        self.edit_url = reverse("recipes:edit", args=[self.recipe.slug])
        self.delete_url = reverse("recipes:delete", args=[self.recipe.slug])

    def test_visitor_is_sent_to_the_login_page(self):
        for url in (self.edit_url, self.delete_url):
            self.assertEqual(self.client_for("visitor").get(url).status_code, 302)

    def test_nobody_but_the_author_can_edit_or_delete_not_even_admin(self):
        for role in ROLES:
            for url in (self.edit_url, self.delete_url):
                with self.subTest(role=role, url=url):
                    self.assertEqual(self.client_for(role).get(url).status_code, 403)
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_every_role_can_edit_and_delete_their_own_recipe(self):
        for role in ROLES:
            with self.subTest(role=role):
                own = make_recipe(self.users[role], f"Own {role}", STATUS_APPROVED)
                client = self.client_for(role)
                self.assertEqual(client.get(reverse("recipes:edit", args=[own.slug])).status_code, 200)
                response = client.post(reverse("recipes:delete", args=[own.slug]))
                self.assertEqual(response.status_code, 302)
                self.assertFalse(Recipe.objects.filter(pk=own.pk).exists())

    def test_expired_premium_user_keeps_an_existing_video_but_cannot_add_a_new_one(self):
        own = make_recipe(self.users["expired"], "Expired Recipe", STATUS_APPROVED)
        RecipeIngredient.objects.create(recipe=own, name="Rice", quantity="1 cup")  # the form needs one of each
        RecipeStep.objects.create(recipe=own, step_number=1, instruction="Cook it")
        own.video.save("old.mp4", ContentFile(MP4_HEADER + b"0" * 100))  # uploaded while premium
        old_name = own.video.name
        client = self.client_for("expired")
        edit_url = reverse("recipes:edit", args=[own.slug])

        client.post(edit_url, build_edit_payload(own, title="Edited after expiry"))
        own.refresh_from_db()
        self.assertEqual(own.title, "Edited after expiry")
        self.assertEqual(own.video.name, old_name)
        self.assertTrue(os.path.exists(own.video.path))

        response = client.post(edit_url, build_edit_payload(own, video=make_video("new.mp4")))
        self.assertEqual(response.status_code, 200)
        own.refresh_from_db()
        self.assertEqual(own.video.name, old_name)


class ModerationAccessTests(RolesBase):
    def setUp(self):
        super().setUp()
        self.pending = make_recipe(self.author, "Needs Review", STATUS_PENDING)
        self.url = reverse("admin:recipes_recipe_changelist")

    def action(self, role, name, **extra):
        data = {"action": name, "_selected_action": [self.pending.pk], **extra}
        return self.client_for(role).post(self.url, data, follow=True)

    def test_only_admin_can_approve_or_reject(self):
        for role in ("visitor", "regular", "premium", "expired", "chef"):
            with self.subTest(role=role):
                self.action(role, "approve_recipes")
                self.action(role, "reject_recipes", apply="1", reason="nope")
                self.pending.refresh_from_db()
                self.assertEqual(self.pending.status, STATUS_PENDING)

        self.action("admin", "approve_recipes")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, STATUS_APPROVED)

        self.action("admin", "reject_recipes", apply="1", reason="Needs more detail")
        self.pending.refresh_from_db()
        self.assertEqual((self.pending.status, self.pending.rejection_reason), (STATUS_REJECTED, "Needs more detail"))


# --------------------------------------------------------------------------
# Test list for the real helpers. Written now so the plan is visible;
# switch them on when the pieces land (see the notes in each skip message).
# --------------------------------------------------------------------------
class PendingRealRoleTests(TestCase):
    @skip("Week 3 Day 3: needs Member 1's real is_premium (Subscription with expires_at in the future)")
    def test_premium_status_comes_from_an_active_subscription(self):
        ...

    @skip("Week 3 Day 3: needs Member 1's real is_premium (a Subscription whose expires_at has passed)")
    def test_expired_subscription_is_not_premium_and_cannot_upload_video(self):
        ...

    @skip("Week 3 Day 3: needs Member 3's ChefProfile and Member 1's real is_chef")
    def test_only_an_approved_chef_profile_counts_as_chef(self):
        ...

    @skip("Week 3 Day 4: video rule wired to real is_premium / is_chef / is_staff")
    def test_can_upload_video_follows_premium_or_chef_or_staff(self):
        ...

    @skip("Week 3 Day 4: can_watch_video on the detail page; decide who may watch with Member 3 first")
    def test_video_is_shown_only_to_allowed_viewers(self):
        ...

    @skip("Week 3 Day 5: moderation of recipes that contain a video")
    def test_admin_can_approve_and_reject_video_recipes(self):
        ...
