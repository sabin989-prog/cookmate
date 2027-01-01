
"""Role tests for recipes (Member 2): visitor, regular, premium, expired, chef, admin.

These tests run in two modes and pick the right one by themselves:

* STUB MODE: Member 1's helpers still return False. Each test user is given a role, and
  accounts.permissions.can_upload_video is replaced by the rule from the plan
  (premium or chef or staff; expired premium: no).
* REAL MODE: the helpers are real. Test users get real data (a Subscription for premium and
  expired, an approved ChefProfile for chef) and nothing is patched. The tests under
  RealRoleHelperTests only run in this mode.

The expectations are identical in both modes.
"""

import os
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import permissions

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import Recipe, RecipeIngredient, RecipeStep
from .test_manage import build_edit_payload
from .test_video import MP4_HEADER, create_payload, make_video
from .tests import make_recipe

User = get_user_model()

ROLES = ("regular", "premium", "expired", "chef", "admin")
EVERYONE = ("visitor",) + ROLES
CAN_UPLOAD_VIDEO = {"premium", "chef", "admin"}

_role_of = {}


def helpers_are_real():
    """True once a staff user can upload video, i.e. Member 1's helpers are no longer stubs."""
    probe = User.objects.create_user("probe_staff", password="pw", is_staff=True)
    try:
        return bool(permissions.can_upload_video(probe))
    finally:
        probe.delete()


def make_user(role, real):
    user = User.objects.create_user(
        f"{role}_user",
        password="pw",
        is_staff=(role == "admin"),
        is_superuser=(role == "admin"),
    )

    if not real:
        _role_of[user.pk] = role
        return user

    now = timezone.now()
    Subscription = apps.get_model("payments", "Subscription")
    ChefProfile = apps.get_model("chefs", "ChefProfile")

    if role == "premium":
        Subscription.objects.create(
            user=user,
            starts_at=now - timedelta(days=5),
            expires_at=now + timedelta(days=25),
        )

    elif role == "expired":
        Subscription.objects.create(
            user=user,
            starts_at=now - timedelta(days=40),
            expires_at=now - timedelta(days=10),
        )

    elif role == "chef":
        ChefProfile.objects.create(
            user=user,
            bio="Test chef",
            specialties="Test",
            experience_years=3,
            service_area="Test",
            status="approved",
        )

    return user


def stub_mode_can_upload_video(user):
    return _role_of.get(user.pk) in CAN_UPLOAD_VIDEO


def attach_video(recipe, name="clip.mp4"):
    recipe.video.save(name, ContentFile(MP4_HEADER + b"0" * 100))
    return recipe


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
        self.real = helpers_are_real()

        if not self.real:
            patcher = mock.patch(
                "accounts.permissions.can_upload_video",
                side_effect=stub_mode_can_upload_video,
            )
            patcher.start()
            self.addCleanup(patcher.stop)

        self.users = {
            role: make_user(role, self.real)
            for role in ROLES
        }

        self.author = User.objects.create_user(
            "author",
            password="pw",
        )

    def client_for(self, role):
        client = Client()

        if role != "visitor":
            client.force_login(self.users[role])

        return client

    def require_real(self):
        if not self.real:
            self.skipTest(
                "Member 1's role helpers are still stubs on this branch"
            )


class BrowseAndVisibilityTests(RolesBase):

    def setUp(self):
        super().setUp()
        self.approved = make_recipe(
            self.author, "Public One", STATUS_APPROVED
        )
        self.pending = make_recipe(
            self.author, "Pending One", STATUS_PENDING
        )
        self.rejected = make_recipe(
            self.author, "Rejected One", STATUS_REJECTED
        )

    def test_every_role_sees_only_approved_recipes_in_the_list(self):
        for role in EVERYONE:
            with self.subTest(role=role):
                recipes = self.client_for(role).get(
                    reverse("recipes:list")
                ).context["recipes"]

                self.assertEqual(
                    [r.title for r in recipes],
                    ["Public One"],
                )

    def test_every_role_can_open_an_approved_recipe(self):
        for role in EVERYONE:
            with self.subTest(role=role):
                response = self.client_for(role).get(
                    reverse("recipes:detail", args=[self.approved.slug])
                )
                self.assertEqual(response.status_code, 200)

    def test_pending_and_rejected_recipes_are_hidden_from_everyone_except_the_owner_and_admin(self):
        for recipe in (self.pending, self.rejected):
            url = reverse("recipes:detail", args=[recipe.slug])

            for role in EVERYONE:
                with self.subTest(role=role, recipe=recipe.title):
                    expected = 200 if role == "admin" else 404
                    self.assertEqual(
                        self.client_for(role).get(url).status_code,
                        expected,
                    )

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
                self.assertEqual(
                    self.client_for(role).get(self.url).status_code,
                    200,
                )

    def test_every_role_creates_a_pending_recipe_never_an_approved_one(self):
        for role in ROLES:
            with self.subTest(role=role):
                self.client_for(role).post(
                    self.url,
                    create_payload(
                        title=f"{role} recipe",
                        status="approved",
                    ),
                )

                recipe = Recipe.objects.get(title=f"{role} recipe")

                self.assertEqual(recipe.status, STATUS_PENDING)
                self.assertEqual(recipe.author, self.users[role])

    def test_pending_recipe_stays_private_until_an_admin_approves_it(self):
        self.client_for("chef").post(
            self.url,
            create_payload(title="Chef dish"),
        )

        recipe = Recipe.objects.get(title="Chef dish")

        public = self.client_for("visitor").get(
            reverse("recipes:list")
        ).context["recipes"]

        self.assertNotIn(recipe, list(public))

        self.client_for("admin").post(
            reverse("admin:recipes_recipe_changelist"),
            {
                "action": "approve_recipes",
                "_selected_action": [recipe.pk],
            },
            follow=True,
        )

        public = self.client_for("visitor").get(
            reverse("recipes:list")
        ).context["recipes"]

        self.assertIn(recipe, list(public))

    def test_video_field_appears_only_for_roles_allowed_to_upload(self):
        for role in ROLES:
            with self.subTest(role=role):
                response = self.client_for(role).get(self.url)

                self.assertEqual(
                    'name="video"' in response.content.decode(),
                    role in CAN_UPLOAD_VIDEO,
                )

    def test_video_upload_matrix(self):
        for role in ROLES:
            with self.subTest(role=role):
                response = self.client_for(role).post(
                    self.url,
                    create_payload(
                        title=f"{role} video",
                        video=make_video(),
                    ),
                )

                saved = Recipe.objects.filter(
                    title=f"{role} video"
                ).first()

                if role in CAN_UPLOAD_VIDEO:
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(
                        saved.video.name.startswith("recipes/videos/")
                    )
                else:
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(
                        response,
                        "available to premium members and chefs",
                    )
                    self.assertIsNone(saved)


class EditDeleteAndOwnershipTests(RolesBase):

    def setUp(self):
        super().setUp()
        self.recipe = make_recipe(
            self.author, "Owned Recipe", STATUS_APPROVED
        )
        self.edit_url = reverse(
            "recipes:edit",
            args=[self.recipe.slug],
        )
        self.delete_url = reverse(
            "recipes:delete",
            args=[self.recipe.slug],
        )

    def test_visitor_is_sent_to_the_login_page(self):
        for url in (self.edit_url, self.delete_url):
            self.assertEqual(
                self.client_for("visitor").get(url).status_code,
                302,
            )

    def test_nobody_but_the_author_can_edit_or_delete_not_even_admin(self):
        for role in ROLES:
            for url in (self.edit_url, self.delete_url):
                with self.subTest(role=role, url=url):
                    self.assertEqual(
                        self.client_for(role).get(url).status_code,
                        403,
                    )

        self.assertTrue(
            Recipe.objects.filter(pk=self.recipe.pk).exists()
        )

    def test_every_role_can_edit_and_delete_their_own_recipe(self):
        for role in ROLES:
            with self.subTest(role=role):
                own = make_recipe(
                    self.users[role],
                    f"Own {role}",
                    STATUS_APPROVED,
                )

                client = self.client_for(role)

                self.assertEqual(
                    client.get(
                        reverse("recipes:edit", args=[own.slug])
                    ).status_code,
                    200,
                )

                response = client.post(
                    reverse("recipes:delete", args=[own.slug])
                )

                self.assertEqual(response.status_code, 302)
                self.assertFalse(
                    Recipe.objects.filter(pk=own.pk).exists()
                )

    def test_expired_premium_user_keeps_an_existing_video_but_cannot_add_a_new_one(self):
        own = make_recipe(
            self.users["expired"],
            "Expired Recipe",
            STATUS_APPROVED,
        )

        RecipeIngredient.objects.create(
            recipe=own,
            name="Rice",
            quantity="1 cup",
        )

        RecipeStep.objects.create(
            recipe=own,
            step_number=1,
            instruction="Cook it",
        )

        attach_video(own, "old.mp4")

        old_name = own.video.name
        client = self.client_for("expired")
        edit_url = reverse("recipes:edit", args=[own.slug])

        client.post(
            edit_url,
            build_edit_payload(
                own,
                title="Edited after expiry",
            ),
        )

        own.refresh_from_db()

        self.assertEqual(own.title, "Edited after expiry")
        self.assertEqual(own.video.name, old_name)
        self.assertTrue(os.path.exists(own.video.path))

        response = client.post(
            edit_url,
            build_edit_payload(
                own,
                video=make_video("new.mp4"),
            ),
        )

        self.assertEqual(response.status_code, 200)

        own.refresh_from_db()
        self.assertEqual(own.video.name, old_name)


class ModerationAccessTests(RolesBase):

    def setUp(self):
        super().setUp()
        self.pending = make_recipe(
            self.author,
            "Needs Review",
            STATUS_PENDING,
        )
        self.url = reverse("admin:recipes_recipe_changelist")

    def action(self, role, name, **extra):
        data = {
            "action": name,
            "_selected_action": [self.pending.pk],
            **extra,
        }

        return self.client_for(role).post(
            self.url,
            data,
            follow=True,
        )

    def test_only_admin_can_approve_or_reject(self):
        for role in (
            "visitor",
            "regular",
            "premium",
            "expired",
            "chef",
        ):
            with self.subTest(role=role):
                self.action(role, "approve_recipes")
                self.action(
                    role,
                    "reject_recipes",
                    apply="1",
                    reason="nope",
                )

                self.pending.refresh_from_db()
                self.assertEqual(
                    self.pending.status,
                    STATUS_PENDING,
                )

        self.action("admin", "approve_recipes")

        self.pending.refresh_from_db()
        self.assertEqual(
            self.pending.status,
            STATUS_APPROVED,
        )

        self.action(
            "admin",
            "reject_recipes",
            apply="1",
            reason="Needs more detail",
        )

        self.pending.refresh_from_db()

        self.assertEqual(
            (
                self.pending.status,
                self.pending.rejection_reason,
            ),
            (
                STATUS_REJECTED,
                "Needs more detail",
            ),
        )


class WatchingVideoTests(RolesBase):
    """The detail page shows the player only when can_watch_video is true."""

    def detail(self, role, recipe):
        return self.client_for(role).get(
            reverse("recipes:detail", args=[recipe.slug])
        )

    def test_everyone_sees_the_player_for_an_approved_video(self):
        recipe = attach_video(
            make_recipe(
                self.author,
                "With Video",
                STATUS_APPROVED,
            )
        )

        for role in EVERYONE:
            with self.subTest(role=role):
                response = self.detail(role, recipe)

                self.assertTrue(
                    response.context["can_watch_video"]
                )
                self.assertContains(response, "<video")

    def test_no_player_when_the_recipe_has_no_video(self):
        recipe = make_recipe(
            self.author,
            "No Video",
            STATUS_APPROVED,
        )

        for role in EVERYONE:
            with self.subTest(role=role):
                response = self.detail(role, recipe)

                self.assertFalse(
                    response.context["can_watch_video"]
                )
                self.assertNotContains(response, "<video")

    def test_a_pending_video_is_only_reachable_and_playable_by_the_owner_and_admin(self):
        recipe = attach_video(
            make_recipe(
                self.author,
                "Pending Video",
                STATUS_PENDING,
            )
        )

        for role in EVERYONE:
            with self.subTest(role=role):
                response = self.detail(role, recipe)

                if role == "admin":
                    self.assertContains(response, "<video")
                else:
                    self.assertEqual(response.status_code, 404)

        owner = Client()
        owner.force_login(self.author)

        self.assertContains(
            owner.get(
                reverse("recipes:detail", args=[recipe.slug])
            ),
            "<video",
        )

    def test_a_video_stays_visible_after_its_authors_premium_expires(self):
        recipe = attach_video(
            make_recipe(
                self.users["expired"],
                "Old Premium Video",
                STATUS_APPROVED,
            )
        )

        for role in ("visitor", "regular", "expired"):
            with self.subTest(role=role):
                self.assertContains(
                    self.detail(role, recipe),
                    "<video",
                )

    def test_admin_approval_publishes_a_video_recipe_and_rejection_hides_it_again(self):
        recipe = attach_video(
            make_recipe(
                self.users["chef"],
                "Chef Video",
                STATUS_PENDING,
            )
        )

        changelist = reverse("admin:recipes_recipe_changelist")

        self.assertEqual(
            self.detail("visitor", recipe).status_code,
            404,
        )

        self.client_for("admin").post(
            changelist,
            {
                "action": "approve_recipes",
                "_selected_action": [recipe.pk],
            },
            follow=True,
        )

        self.assertContains(
            self.detail("visitor", recipe),
            "<video",
        )

        self.client_for("admin").post(
            changelist,
            {
                "action": "reject_recipes",
                "_selected_action": [recipe.pk],
                "apply": "1",
                "reason": "Video is blurry",
            },
            follow=True,
        )

        self.assertEqual(
            self.detail("visitor", recipe).status_code,
            404,
        )

        self.assertContains(
            self.detail("chef", recipe),
            "Video is blurry",
        )

    def test_a_rejected_video_recipe_can_be_resubmitted_and_approved_again(self):
        recipe = attach_video(
            make_recipe(
                self.users["premium"],
                "Resubmit Video",
                STATUS_PENDING,
            )
        )

        RecipeIngredient.objects.create(
            recipe=recipe,
            name="Rice",
            quantity="1 cup",
        )

        RecipeStep.objects.create(
            recipe=recipe,
            step_number=1,
            instruction="Cook it",
        )

        video_name = recipe.video.name
        changelist = reverse("admin:recipes_recipe_changelist")
        admin = self.client_for("admin")

        admin.post(
            changelist,
            {
                "action": "reject_recipes",
                "_selected_action": [recipe.pk],
                "apply": "1",
                "reason": "Too dark",
            },
            follow=True,
        )

        recipe.refresh_from_db()

        self.assertEqual(recipe.status, STATUS_REJECTED)
        self.assertTrue(os.path.exists(recipe.video.path))

        self.client_for("premium").post(
            reverse("recipes:edit", args=[recipe.slug]),
            build_edit_payload(
                recipe,
                title="Brighter video",
            ),
        )

        recipe.refresh_from_db()

        self.assertEqual(
            (recipe.status, recipe.rejection_reason),
            (STATUS_PENDING, ""),
        )

        self.assertEqual(recipe.video.name, video_name)

        admin.post(
            changelist,
            {
                "action": "approve_recipes",
                "_selected_action": [recipe.pk],
            },
            follow=True,
        )

        self.assertContains(
            self.detail("visitor", recipe),
            "<video",
        )


class RealRoleHelperTests(RolesBase):
    """Only run when Member 1's helpers are real."""

    def test_premium_status_comes_from_an_active_subscription(self):
        self.require_real()

        for role in EVERYONE[1:]:
            with self.subTest(role=role):
                self.assertEqual(
                    permissions.is_premium(self.users[role]),
                    role == "premium",
                )

    def test_expired_subscription_is_not_premium_and_cannot_upload_video(self):
        self.require_real()

        self.assertFalse(
            permissions.is_premium(self.users["expired"])
        )

        self.assertFalse(
            permissions.can_upload_video(self.users["expired"])
        )

    def test_only_an_approved_chef_profile_counts_as_chef(self):
        self.require_real()

        ChefProfile = apps.get_model("chefs", "ChefProfile")

        self.assertTrue(
            permissions.is_chef(self.users["chef"])
        )

        for status in ("pending", "rejected"):
            applicant = User.objects.create_user(
                f"{status}_applicant",
                password="pw",
            )

            ChefProfile.objects.create(
                user=applicant,
                bio="x",
                specialties="x",
                experience_years=1,
                service_area="x",
                status=status,
            )

            self.assertFalse(
                permissions.is_chef(applicant),
                status,
            )

        for role in ("regular", "premium", "expired", "admin"):
            self.assertFalse(
                permissions.is_chef(self.users[role]),
                role,
            )

    def test_can_upload_video_follows_premium_or_chef_or_staff(self):
        self.require_real()

        for role in ROLES:
            with self.subTest(role=role):
                self.assertEqual(
                    permissions.can_upload_video(self.users[role]),
                    role in CAN_UPLOAD_VIDEO,
                )

    def test_the_helpers_accept_anonymous_visitors(self):
        self.require_real()

        visitor = AnonymousUser()

        self.assertFalse(permissions.is_premium(visitor))
        self.assertFalse(permissions.is_chef(visitor))
        self.assertFalse(permissions.can_upload_video(visitor))


class RoleChangeTests(RolesBase):
    """What happens when a user's role changes."""

    def setUp(self):
        super().setUp()
        self.require_real()

        self.Subscription = apps.get_model(
            "payments",
            "Subscription",
        )

        self.ChefProfile = apps.get_model(
            "chefs",
            "ChefProfile",
        )

    def upload(self, role, title):
        return self.client_for(role).post(
            reverse("recipes:create"),
            create_payload(
                title=title,
                video=make_video(),
            ),
        )

    def test_upload_stops_when_premium_expires_but_the_existing_video_stays(self):
        self.assertEqual(
            self.upload("premium", "Before expiry").status_code,
            302,
        )

        recipe = Recipe.objects.get(title="Before expiry")

        Recipe.objects.filter(pk=recipe.pk).update(
            status=STATUS_APPROVED
        )

        # Subscription status is calculated from expires_at.
        # There is no database status field to update.
        self.Subscription.objects.filter(
            user=self.users["premium"]
        ).update(
            expires_at=timezone.now() - timedelta(days=1)
        )

        response = self.upload("premium", "After expiry")

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            Recipe.objects.filter(title="After expiry").exists()
        )

        page = self.client_for("visitor").get(
            reverse("recipes:detail", args=[recipe.slug])
        )

        self.assertContains(page, "<video")

    def test_renewing_premium_restores_video_upload(self):
        self.assertEqual(
            self.upload("expired", "While expired").status_code,
            200,
        )

        now = timezone.now()

        # Renew by moving the expiry date into the future.
        self.Subscription.objects.filter(
            user=self.users["expired"]
        ).update(
            starts_at=now,
            expires_at=now + timedelta(days=25),
        )

        self.assertEqual(
            self.upload("expired", "After renewal").status_code,
            302,
        )

        self.assertTrue(
            Recipe.objects.get(title="After renewal").video
        )

    def test_a_chef_loses_video_rights_when_the_profile_is_no_longer_approved(self):
        profile = self.ChefProfile.objects.get(
            user=self.users["chef"]
        )

        self.ChefProfile.objects.filter(
            pk=profile.pk
        ).update(status="rejected")

        self.assertEqual(
            self.upload("chef", "Chef while rejected").status_code,
            200,
        )

        self.ChefProfile.objects.filter(
            pk=profile.pk
        ).update(status="approved")

        self.assertEqual(
            self.upload("chef", "Chef approved again").status_code,
            302,
        )
