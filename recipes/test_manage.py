import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import Recipe, RecipeIngredient, RecipeStep
from .tests import make_image, make_recipe

User = get_user_model()


def build_edit_payload(recipe, **overrides):
    """Form data that resubmits the recipe unchanged: 2 ingredients, 3 steps, 3 blank rows each."""
    data = {
        "title": recipe.title, "description": recipe.description,
        "cooking_time": recipe.cooking_time, "location": recipe.location, "season": recipe.season,
    }
    ingredients = list(recipe.ingredients.all())
    steps = list(recipe.steps.all())
    data.update({
        "ingredients-TOTAL_FORMS": len(ingredients) + 3, "ingredients-INITIAL_FORMS": len(ingredients),
        "ingredients-MIN_NUM_FORMS": 0, "ingredients-MAX_NUM_FORMS": 1000,
        "steps-TOTAL_FORMS": len(steps) + 3, "steps-INITIAL_FORMS": len(steps),
        "steps-MIN_NUM_FORMS": 0, "steps-MAX_NUM_FORMS": 1000,
    })
    for i, ing in enumerate(ingredients):
        data.update({f"ingredients-{i}-id": ing.pk, f"ingredients-{i}-recipe": recipe.pk,
                     f"ingredients-{i}-name": ing.name, f"ingredients-{i}-quantity": ing.quantity})
    for i, step in enumerate(steps):
        data.update({f"steps-{i}-id": step.pk, f"steps-{i}-recipe": recipe.pk,
                     f"steps-{i}-instruction": step.instruction})
    data.update(overrides)
    return data


class ManageBase(TestCase):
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
        self.owner = User.objects.create_user("owner", password="pw")
        self.other = User.objects.create_user("other", password="pw")
        self.recipe = make_recipe(self.owner, "Original Dal", STATUS_APPROVED)
        for name, qty in (("Lentils", "1 cup"), ("Salt", "1 tsp")):
            RecipeIngredient.objects.create(recipe=self.recipe, name=name, quantity=qty)
        for number, text in enumerate(("Wash", "Boil", "Serve"), start=1):
            RecipeStep.objects.create(recipe=self.recipe, step_number=number, instruction=text)
        self.edit_url = reverse("recipes:edit", args=[self.recipe.slug])
        self.delete_url = reverse("recipes:delete", args=[self.recipe.slug])


class RecipeEditTests(ManageBase):
    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(self.edit_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_non_owner_gets_403(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.edit_url).status_code, 403)
        self.assertEqual(self.client.post(self.edit_url, build_edit_payload(self.recipe)).status_code, 403)

    def test_unknown_slug_is_404(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("recipes:edit", args=["nope"])).status_code, 404)

    def test_owner_sees_form_filled_with_current_values(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.edit_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Edit recipe")
        self.assertContains(response, "Original Dal")
        self.assertContains(response, "Lentils")
        self.assertContains(response, "Boil")

    def test_editing_approved_recipe_resets_to_pending_and_keeps_slug(self):
        self.client.force_login(self.owner)
        data = build_edit_payload(self.recipe, title="Renamed Dal", **{"ingredients-0-quantity": "2 cups"})
        response = self.client.post(self.edit_url, data)
        self.recipe.refresh_from_db()
        self.assertRedirects(response, reverse("recipes:detail", args=[self.recipe.slug]))
        self.assertEqual(self.recipe.title, "Renamed Dal")
        self.assertEqual(self.recipe.slug, "original-dal")
        self.assertEqual(self.recipe.status, STATUS_PENDING)
        self.assertEqual(self.recipe.ingredients.get(name="Lentils").quantity, "2 cups")

    def test_edited_recipe_leaves_the_public_list(self):
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(self.recipe))
        self.client.logout()
        self.assertEqual(self.client.get(reverse("recipes:list")).context["recipes"].paginator.count, 0)

    def test_editing_rejected_recipe_resubmits_it_and_clears_reason(self):
        Recipe.objects.filter(pk=self.recipe.pk).update(
            status=STATUS_REJECTED, rejection_reason="Add more detail")
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(self.recipe))
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.status, STATUS_PENDING)
        self.assertEqual(self.recipe.rejection_reason, "")

    def test_status_and_author_cannot_be_changed_through_the_form(self):
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(
            self.recipe, status=STATUS_APPROVED, author=self.other.pk))
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.status, STATUS_PENDING)
        self.assertEqual(self.recipe.author, self.owner)

    def test_steps_can_be_removed_and_added_and_stay_consecutive(self):
        self.client.force_login(self.owner)
        data = build_edit_payload(self.recipe, **{
            "steps-0-DELETE": "on",            # remove "Wash"
            "steps-3-instruction": "Garnish",  # add a new step at the end
        })
        self.client.post(self.edit_url, data)
        self.assertEqual(
            list(self.recipe.steps.values_list("step_number", "instruction")),
            [(1, "Boil"), (2, "Serve"), (3, "Garnish")],
        )

    def test_ingredients_can_be_removed_and_added(self):
        self.client.force_login(self.owner)
        data = build_edit_payload(self.recipe, **{
            "ingredients-1-DELETE": "on",
            "ingredients-2-name": "Turmeric", "ingredients-2-quantity": "1 pinch",
        })
        self.client.post(self.edit_url, data)
        self.assertEqual(
            sorted(self.recipe.ingredients.values_list("name", flat=True)), ["Lentils", "Turmeric"])

    def test_cannot_remove_every_ingredient(self):
        self.client.force_login(self.owner)
        data = build_edit_payload(self.recipe, **{"ingredients-0-DELETE": "on", "ingredients-1-DELETE": "on"})
        response = self.client.post(self.edit_url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add at least one ingredient.")
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.ingredients.count(), 2)
        self.assertEqual(self.recipe.status, STATUS_APPROVED)  # nothing was saved

    def test_invalid_edit_saves_nothing(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.edit_url, build_edit_payload(self.recipe, title="Changed", cooking_time=0))
        self.assertEqual(response.status_code, 200)
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Original Dal")
        self.assertEqual(self.recipe.status, STATUS_APPROVED)

    def test_replacing_the_image_deletes_the_old_file(self):
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(self.recipe, image=make_image(name="first.png")))
        self.recipe.refresh_from_db()
        first_path = self.recipe.image.path
        self.assertTrue(os.path.exists(first_path))
        self.client.post(self.edit_url, build_edit_payload(self.recipe, image=make_image("JPEG", "second.jpg")))
        self.recipe.refresh_from_db()
        self.assertTrue(os.path.exists(self.recipe.image.path))
        self.assertFalse(os.path.exists(first_path))

    def test_bad_image_on_edit_is_rejected(self):
        self.client.force_login(self.owner)
        fake = SimpleUploadedFile("fake.png", b"not an image")
        response = self.client.post(self.edit_url, build_edit_payload(self.recipe, image=fake))
        self.assertEqual(response.status_code, 200)
        self.recipe.refresh_from_db()
        self.assertFalse(self.recipe.image)

    def test_unchanged_image_survives_an_edit(self):
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(self.recipe, image=make_image()))
        self.recipe.refresh_from_db()
        kept = self.recipe.image.name
        self.client.post(self.edit_url, build_edit_payload(self.recipe, title="Again"))
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.image.name, kept)


class RecipeDeleteTests(ManageBase):
    def test_anonymous_is_redirected_to_login(self):
        self.assertEqual(self.client.get(self.delete_url).status_code, 302)
        self.assertEqual(self.client.post(self.delete_url).status_code, 302)
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_non_owner_cannot_delete(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_get_shows_confirmation_and_deletes_nothing(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.delete_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Original Dal")
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_post_deletes_recipe_ingredients_steps_and_image(self):
        self.client.force_login(self.owner)
        self.client.post(self.edit_url, build_edit_payload(self.recipe, image=make_image()))
        self.recipe.refresh_from_db()
        image_path = self.recipe.image.path
        response = self.client.post(self.delete_url)
        self.assertRedirects(response, reverse("recipes:list"), fetch_redirect_response=False)
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())
        self.assertEqual(RecipeIngredient.objects.count(), 0)
        self.assertEqual(RecipeStep.objects.count(), 0)
        self.assertFalse(os.path.exists(image_path))

    def test_pending_recipe_can_be_deleted_by_its_owner(self):
        pending = make_recipe(self.owner, "Pending One", STATUS_PENDING)
        self.client.force_login(self.owner)
        self.client.post(reverse("recipes:delete", args=[pending.slug]))
        self.assertFalse(Recipe.objects.filter(pk=pending.pk).exists())


class DetailOwnerLinksTests(ManageBase):
    def test_owner_sees_edit_and_delete_links(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("recipes:detail", args=[self.recipe.slug]))
        self.assertContains(response, self.edit_url)
        self.assertContains(response, self.delete_url)

    def test_other_users_and_visitors_do_not(self):
        url = reverse("recipes:detail", args=[self.recipe.slug])
        for user in (None, self.other):
            self.client.logout()
            if user:
                self.client.force_login(user)
            response = self.client.get(url)
            self.assertNotContains(response, self.edit_url)
            self.assertNotContains(response, self.delete_url)
