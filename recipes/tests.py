import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .forms import RecipeForm
from .models import Recipe, RecipeIngredient, RecipeStep

User = get_user_model()


def make_recipe(author, title="Test Dal", status=STATUS_PENDING, **kwargs):
    defaults = dict(
        description="Tasty",
        cooking_time=20,
        location="hills",
        season="winter",
    )
    defaults.update(kwargs)
    return Recipe.objects.create(author=author, title=title, status=status, **defaults)


def make_image(fmt="PNG", name="photo.png", size=(40, 40)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, fmt)
    return SimpleUploadedFile(name, buffer.getvalue())


class RecipeModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("cook", password="pw")

    def test_default_status_is_pending(self):
        recipe = Recipe.objects.create(
            title="Momo", description="x", cooking_time=10,
            location="hills", season="winter", author=self.user,
        )
        self.assertEqual(recipe.status, STATUS_PENDING)

    def test_slug_is_created_from_title(self):
        self.assertEqual(make_recipe(self.user, "Chicken Momo").slug, "chicken-momo")

    def test_duplicate_titles_get_unique_slugs(self):
        first = make_recipe(self.user, "Dal Bhat")
        second = make_recipe(self.user, "Dal Bhat")
        third = make_recipe(self.user, "Dal Bhat")
        self.assertEqual(
            [first.slug, second.slug, third.slug],
            ["dal-bhat", "dal-bhat-2", "dal-bhat-3"],
        )

    def test_slug_does_not_change_when_title_changes(self):
        recipe = make_recipe(self.user, "Old Title")
        recipe.title = "New Title"
        recipe.save()
        recipe.refresh_from_db()
        self.assertEqual(recipe.slug, "old-title")

    def test_title_with_only_symbols_gets_fallback_slug(self):
        self.assertEqual(make_recipe(self.user, "!!!").slug, "recipe")

    def test_str_returns_title(self):
        self.assertEqual(str(make_recipe(self.user, "Yomari")), "Yomari")

    def test_steps_are_returned_in_order(self):
        recipe = make_recipe(self.user)
        RecipeStep.objects.create(recipe=recipe, step_number=2, instruction="second")
        RecipeStep.objects.create(recipe=recipe, step_number=1, instruction="first")
        self.assertEqual(
            list(recipe.steps.values_list("instruction", flat=True)), ["first", "second"]
        )


class RecipeVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user("author", password="pw")
        cls.other = User.objects.create_user("other", password="pw")
        cls.staff = User.objects.create_user("staff", password="pw", is_staff=True)
        cls.approved = make_recipe(cls.author, "Approved One", STATUS_APPROVED)
        cls.pending = make_recipe(cls.author, "Pending One", STATUS_PENDING)
        cls.rejected = make_recipe(cls.author, "Rejected One", STATUS_REJECTED)

    def test_list_shows_only_approved_recipes(self):
        response = self.client.get(reverse("recipes:list"))
        titles = [recipe.title for recipe in response.context["recipes"]]
        self.assertEqual(titles, ["Approved One"])

    def test_list_is_paginated_by_12(self):
        for number in range(13):
            make_recipe(self.author, f"Extra {number}", STATUS_APPROVED)
        response = self.client.get(reverse("recipes:list"))
        self.assertEqual(len(response.context["recipes"]), 12)
        page_two = self.client.get(reverse("recipes:list"), {"page": 2})
        self.assertEqual(len(page_two.context["recipes"]), 2)  # 14 approved in total

    def test_visitor_gets_404_for_pending_and_rejected(self):
        for recipe in (self.pending, self.rejected):
            response = self.client.get(reverse("recipes:detail", args=[recipe.slug]))
            self.assertEqual(response.status_code, 404)

    def test_other_logged_in_user_gets_404_for_pending(self):
        self.client.force_login(self.other)
        response = self.client.get(reverse("recipes:detail", args=[self.pending.slug]))
        self.assertEqual(response.status_code, 404)

    def test_owner_and_staff_can_open_pending(self):
        for user in (self.author, self.staff):
            self.client.force_login(user)
            response = self.client.get(reverse("recipes:detail", args=[self.pending.slug]))
            self.assertEqual(response.status_code, 200)

    def test_detail_increases_view_count(self):
        url = reverse("recipes:detail", args=[self.approved.slug])
        self.client.get(url)
        self.client.get(url)
        self.approved.refresh_from_db()
        self.assertEqual(self.approved.view_count, 2)


class RecipeFormTests(TestCase):
    base = dict(
        title="Form Test", description="x", cooking_time=15, location="hills", season="winter"
    )

    def test_cooking_time_must_be_above_zero(self):
        form = RecipeForm(data={**self.base, "cooking_time": 0})
        self.assertFalse(form.is_valid())
        self.assertIn("cooking_time", form.errors)

    def test_required_fields(self):
        form = RecipeForm(data={})
        self.assertEqual(
            set(form.errors), {"title", "description", "cooking_time", "location", "season"}
        )

    def test_image_formats(self):
        for fmt, name in (("PNG", "a.png"), ("JPEG", "a.jpg"), ("WEBP", "a.webp")):
            form = RecipeForm(data=self.base, files={"image": make_image(fmt, name)})
            self.assertTrue(form.is_valid(), f"{fmt}: {form.errors}")
        gif = RecipeForm(data=self.base, files={"image": make_image("GIF", "a.gif")})
        self.assertFalse(gif.is_valid())
        self.assertIn("image", gif.errors)

    def test_fake_image_is_rejected(self):
        fake = SimpleUploadedFile("fake.png", b"not an image")
        form = RecipeForm(data=self.base, files={"image": fake})
        self.assertFalse(form.is_valid())

    def test_image_over_2mb_is_rejected(self):
        big = SimpleUploadedFile("big.png", make_image().read() + b"0" * (2 * 1024 * 1024))
        form = RecipeForm(data=self.base, files={"image": big})
        self.assertFalse(form.is_valid())
        self.assertIn("2 MB", form.errors["image"][0])

    def test_author_and_status_are_not_form_fields(self):
        self.assertNotIn("author", RecipeForm().fields)
        self.assertNotIn("status", RecipeForm().fields)


class RecipeCreateViewTests(TestCase):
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

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("creator", password="pw")
        cls.other = User.objects.create_user("someone", password="pw")
        cls.url = reverse("recipes:create")

    def payload(self, **overrides):
        data = {
            "title": "Created Recipe", "description": "Nice", "cooking_time": 30,
            "location": "terai", "season": "summer",
            "ingredients-TOTAL_FORMS": 3, "ingredients-INITIAL_FORMS": 0,
            "ingredients-MIN_NUM_FORMS": 0, "ingredients-MAX_NUM_FORMS": 1000,
            "ingredients-0-name": "Rice", "ingredients-0-quantity": "2 cups",
            "ingredients-1-name": "Salt", "ingredients-1-quantity": "1 tsp",
            "ingredients-2-name": "", "ingredients-2-quantity": "",
            "steps-TOTAL_FORMS": 3, "steps-INITIAL_FORMS": 0,
            "steps-MIN_NUM_FORMS": 0, "steps-MAX_NUM_FORMS": 1000,
            "steps-0-instruction": "Wash the rice",
            "steps-1-instruction": "Boil it",
            "steps-2-instruction": "",
        }
        data.update(overrides)
        return data

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        self.assertEqual(Recipe.objects.count(), 0)

    def test_creates_pending_recipe_with_ingredients_and_numbered_steps(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, self.payload(image=make_image()))
        recipe = Recipe.objects.get(title="Created Recipe")
        self.assertRedirects(response, reverse("recipes:detail", args=[recipe.slug]))
        self.assertEqual(recipe.status, STATUS_PENDING)
        self.assertEqual(recipe.author, self.user)
        self.assertTrue(recipe.image.name.startswith("recipes/"))
        self.assertEqual(recipe.ingredients.count(), 2)
        self.assertEqual(
            list(recipe.steps.values_list("step_number", "instruction")),
            [(1, "Wash the rice"), (2, "Boil it")],
        )

    def test_author_and_status_cannot_be_set_from_the_form(self):
        self.client.force_login(self.user)
        self.client.post(
            self.url, self.payload(status=STATUS_APPROVED, author=self.other.pk)
        )
        recipe = Recipe.objects.get(title="Created Recipe")
        self.assertEqual(recipe.status, STATUS_PENDING)
        self.assertEqual(recipe.author, self.user)

    def test_removed_rows_are_skipped_and_steps_stay_consecutive(self):
        self.client.force_login(self.user)
        data = self.payload(**{"steps-0-DELETE": "on", "steps-2-instruction": "Serve"})
        self.client.post(self.url, data)
        recipe = Recipe.objects.get(title="Created Recipe")
        self.assertEqual(
            list(recipe.steps.values_list("step_number", "instruction")),
            [(1, "Boil it"), (2, "Serve")],
        )

    def test_needs_at_least_one_ingredient_and_one_step(self):
        self.client.force_login(self.user)
        data = self.payload(**{
            "ingredients-0-name": "", "ingredients-0-quantity": "",
            "ingredients-1-name": "", "ingredients-1-quantity": "",
            "steps-0-instruction": "", "steps-1-instruction": "",
        })
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Recipe.objects.count(), 0)
        self.assertContains(response, "Add at least one ingredient.")
        self.assertContains(response, "Add at least one step.")

    def test_half_filled_ingredient_row_is_an_error(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, self.payload(**{"ingredients-1-quantity": ""}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Recipe.objects.count(), 0)

    def test_invalid_main_form_saves_nothing(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, self.payload(cooking_time=0))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Recipe.objects.count(), 0)
        self.assertEqual(RecipeIngredient.objects.count(), 0)

    def test_form_page_renders_with_both_formsets(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ingredients-TOTAL_FORMS")
        self.assertContains(response, "steps-TOTAL_FORMS")
