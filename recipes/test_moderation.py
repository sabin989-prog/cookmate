from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .admin import RecipeAdmin
from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import Recipe
from .tests import make_recipe

User = get_user_model()


class ModerationActionTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser("boss", "boss@example.com", "pw")
        self.author = User.objects.create_user("author", password="pw")
        self.pending_a = make_recipe(self.author, "Pending A", STATUS_PENDING)
        self.pending_b = make_recipe(self.author, "Pending B", STATUS_PENDING)
        self.approved = make_recipe(self.author, "Approved C", STATUS_APPROVED)
        self.url = reverse("admin:recipes_recipe_changelist")
        self.client.force_login(self.boss)

    def run_action(self, action, recipes, **extra):
        data = {"action": action, "_selected_action": [r.pk for r in recipes], **extra}
        return self.client.post(self.url, data, follow=True)

    def status_of(self, recipe):
        return Recipe.objects.get(pk=recipe.pk).status

    # --- approve ---

    def test_approve_publishes_the_selected_recipes(self):
        response = self.run_action("approve_recipes", [self.pending_a, self.pending_b])
        self.assertEqual(self.status_of(self.pending_a), STATUS_APPROVED)
        self.assertEqual(self.status_of(self.pending_b), STATUS_APPROVED)
        self.assertContains(response, "2 recipe(s) approved.")
        public = Client().get(reverse("recipes:list")).context["recipes"]
        self.assertEqual(public.paginator.count, 3)

    def test_approve_clears_an_old_rejection_reason(self):
        Recipe.objects.filter(pk=self.pending_a.pk).update(
            status=STATUS_REJECTED, rejection_reason="Needs photos")
        self.run_action("approve_recipes", [self.pending_a])
        recipe = Recipe.objects.get(pk=self.pending_a.pk)
        self.assertEqual(recipe.status, STATUS_APPROVED)
        self.assertEqual(recipe.rejection_reason, "")

    def test_approve_reports_recipes_that_were_already_approved(self):
        response = self.run_action("approve_recipes", [self.pending_a, self.approved])
        self.assertContains(response, "1 recipe(s) approved. 1 already approved.")

    def test_approve_updates_the_modified_time(self):
        old = timezone.now() - timedelta(days=3)
        Recipe.objects.filter(pk=self.pending_a.pk).update(updated_at=old)
        self.run_action("approve_recipes", [self.pending_a])
        self.assertGreater(Recipe.objects.get(pk=self.pending_a.pk).updated_at, old)

    # --- reject ---

    def test_reject_first_asks_for_a_reason_and_changes_nothing(self):
        response = self.run_action("reject_recipes", [self.pending_a, self.pending_b])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reason shown to the author")
        self.assertContains(response, "Pending A")
        self.assertContains(response, "Pending B")
        self.assertEqual(self.status_of(self.pending_a), STATUS_PENDING)
        self.assertEqual(self.status_of(self.pending_b), STATUS_PENDING)

    def test_reject_with_a_reason_saves_it_and_hides_the_recipe(self):
        response = self.run_action(
            "reject_recipes", [self.pending_a, self.pending_b],
            apply="1", reason="  Please add clearer steps.  ")
        self.assertContains(response, "2 recipe(s) rejected.")
        for recipe in (self.pending_a, self.pending_b):
            saved = Recipe.objects.get(pk=recipe.pk)
            self.assertEqual(saved.status, STATUS_REJECTED)
            self.assertEqual(saved.rejection_reason, "Please add clearer steps.")
        public = Client().get(reverse("recipes:list")).context["recipes"]
        self.assertEqual([r.title for r in public], ["Approved C"])

    def test_reason_is_optional(self):
        self.run_action("reject_recipes", [self.pending_a], apply="1", reason="")
        saved = Recipe.objects.get(pk=self.pending_a.pk)
        self.assertEqual(saved.status, STATUS_REJECTED)
        self.assertEqual(saved.rejection_reason, "")

    def test_rejecting_an_approved_recipe_unpublishes_it(self):
        self.run_action("reject_recipes", [self.approved], apply="1", reason="Copied content")
        self.assertEqual(self.status_of(self.approved), STATUS_REJECTED)
        public = Client().get(reverse("recipes:list")).context["recipes"]
        self.assertEqual(public.paginator.count, 0)

    def test_author_sees_the_reason_on_their_rejected_recipe(self):
        self.run_action("reject_recipes", [self.pending_a], apply="1", reason="Add more detail")
        author_client = Client()
        author_client.force_login(self.author)
        response = author_client.get(reverse("recipes:detail", args=[self.pending_a.slug]))
        self.assertContains(response, "Add more detail")

    # --- permissions ---

    def test_non_staff_users_cannot_reach_the_admin_list(self):
        client = Client()
        client.force_login(self.author)
        self.assertEqual(client.get(self.url).status_code, 302)

    def test_staff_with_view_only_permission_cannot_run_actions(self):
        viewer = User.objects.create_user("viewer", password="pw", is_staff=True)
        viewer.user_permissions.add(Permission.objects.get(codename="view_recipe"))
        client = Client()
        client.force_login(viewer)
        data = {"action": "approve_recipes", "_selected_action": [self.pending_a.pk]}
        client.post(self.url, data, follow=True)
        self.assertEqual(self.status_of(self.pending_a), STATUS_PENDING)

    def test_staff_with_change_permission_can_run_actions(self):
        editor = User.objects.create_user("editor", password="pw", is_staff=True)
        editor.user_permissions.add(
            Permission.objects.get(codename="view_recipe"),
            Permission.objects.get(codename="change_recipe"),
        )
        client = Client()
        client.force_login(editor)
        data = {"action": "approve_recipes", "_selected_action": [self.pending_a.pk]}
        client.post(self.url, data, follow=True)
        self.assertEqual(self.status_of(self.pending_a), STATUS_APPROVED)

    # --- editing a single recipe in the admin ---

    def test_saving_as_approved_in_the_admin_form_clears_the_reason(self):
        self.pending_a.status = STATUS_APPROVED
        self.pending_a.rejection_reason = "Old reason"
        RecipeAdmin(Recipe, admin.site).save_model(None, self.pending_a, None, True)
        self.assertEqual(Recipe.objects.get(pk=self.pending_a.pk).rejection_reason, "")

    def test_saving_as_rejected_in_the_admin_form_keeps_the_reason(self):
        self.pending_a.status = STATUS_REJECTED
        self.pending_a.rejection_reason = "Typed by the admin"
        RecipeAdmin(Recipe, admin.site).save_model(None, self.pending_a, None, True)
        self.assertEqual(Recipe.objects.get(pk=self.pending_a.pk).rejection_reason, "Typed by the admin")
