from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from recipes.choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from recipes.models import Recipe

from .models import SavedRecipe
from .saved import is_saved, saved_ids, saved_recipes_for
from .testing import TEST_TEMPLATES

User = get_user_model()
PASSWORD = "Str0ng-pass-123"


def make_recipe(author, title="Momo", status=STATUS_APPROVED):
    return Recipe.objects.create(
        title=title, description="Tasty", cooking_time=30, location="kathmandu",
        season="all_year", author=author, status=status,
    )


class SavedBase(TestCase):
    def setUp(self):
        self.sita = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.ram = User.objects.create_user("ram", "ram@example.com", PASSWORD)
        self.recipe = make_recipe(self.ram, "Momo")
        self.client.force_login(self.sita)

    def toggle(self, recipe=None, **data):
        recipe = recipe or self.recipe
        return self.client.post(reverse("accounts:toggle_save", args=[recipe.slug]), data)


class SavedRecipeModelTests(SavedBase):
    def test_a_user_cannot_save_the_same_recipe_twice(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)

    def test_two_users_can_save_the_same_recipe(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        SavedRecipe.objects.create(user=self.ram, recipe=self.recipe)
        self.assertEqual(self.recipe.saves.count(), 2)  # the popularity score

    def test_str(self):
        saved = SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        self.assertEqual(str(saved), "sita saved Momo")

    def test_deleting_a_user_removes_their_saves(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        self.sita.delete()
        self.assertEqual(SavedRecipe.objects.count(), 0)

    def test_deleting_a_recipe_removes_its_saves(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        self.recipe.delete()
        self.assertEqual(SavedRecipe.objects.count(), 0)


class ToggleSaveTests(SavedBase):
    def test_first_post_saves_and_second_post_removes(self):
        self.toggle()
        self.assertTrue(SavedRecipe.objects.filter(user=self.sita, recipe=self.recipe).exists())
        self.toggle()
        self.assertFalse(SavedRecipe.objects.filter(user=self.sita, recipe=self.recipe).exists())

    def test_redirects_back_to_the_recipe_by_default(self):
        response = self.toggle()
        self.assertRedirects(response, reverse("recipes:detail", args=[self.recipe.slug]), fetch_redirect_response=False)

    def test_redirects_to_a_safe_next_page(self):
        response = self.toggle(next="/search/?q=momo")
        self.assertRedirects(response, "/search/?q=momo", fetch_redirect_response=False)

    def test_ignores_an_unsafe_next_page(self):
        for bad in ("https://evil.example.com/", "//evil.example.com/", "javascript:alert(1)"):
            response = self.toggle(next=bad)
            self.assertRedirects(
                response, reverse("recipes:detail", args=[self.recipe.slug]), fetch_redirect_response=False
            )

    def test_messages_say_what_happened(self):
        saved = self.toggle()
        self.assertEqual([str(m) for m in saved.wsgi_request._messages], ["Saved \u201cMomo\u201d."])
        removed = self.toggle()
        self.assertEqual(
            [str(m) for m in removed.wsgi_request._messages][-1], "Removed \u201cMomo\u201d from your saved recipes."
        )

    def test_get_is_not_allowed(self):
        response = self.client.get(reverse("accounts:toggle_save", args=[self.recipe.slug]))
        self.assertEqual(response.status_code, 405)
        self.assertEqual(SavedRecipe.objects.count(), 0)

    def test_visitor_is_sent_to_login_and_nothing_is_saved(self):
        self.client.logout()
        response = self.toggle(next=reverse("recipes:detail", args=[self.recipe.slug]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertIn("next=", response["Location"])
        self.assertEqual(SavedRecipe.objects.count(), 0)

    def test_only_approved_recipes_can_be_saved(self):
        for status in (STATUS_PENDING, STATUS_REJECTED):
            hidden = make_recipe(self.ram, f"Hidden {status}", status=status)
            self.assertEqual(self.toggle(hidden).status_code, 404)
        self.assertEqual(SavedRecipe.objects.count(), 0)

    def test_authors_cannot_save_their_own_unapproved_recipe_either(self):
        mine = make_recipe(self.sita, "Mine", status=STATUS_PENDING)
        self.assertEqual(self.toggle(mine).status_code, 404)

    def test_a_saved_recipe_can_still_be_removed_after_it_is_unapproved(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        Recipe.objects.filter(pk=self.recipe.pk).update(status=STATUS_REJECTED)
        self.toggle()
        self.assertEqual(SavedRecipe.objects.count(), 0)

    def test_unknown_recipe_is_404(self):
        response = self.client.post(reverse("accounts:toggle_save", args=["no-such-recipe"]))
        self.assertEqual(response.status_code, 404)

    def test_saves_belong_to_one_user_only(self):
        self.toggle()
        self.client.force_login(self.ram)
        self.assertFalse(is_saved(self.ram, self.recipe))
        self.assertTrue(is_saved(self.sita, self.recipe))


@override_settings(TEMPLATES=TEST_TEMPLATES)
class SavedPageTests(SavedBase):
    def url(self, page=None):
        return reverse("accounts:saved") + (f"?page={page}" if page else "")

    def test_url(self):
        self.assertEqual(reverse("accounts:saved"), "/accounts/saved/")

    def test_visitor_is_redirected_to_login(self):
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.url()), f"{reverse('accounts:login')}?next={self.url()}", fetch_redirect_response=False
        )

    def test_empty_state_when_nothing_is_saved(self):
        response = self.client.get(self.url())
        self.assertContains(response, "Nothing saved yet")
        self.assertTemplateUsed(response, "discovery/saved.html")

    def test_shows_only_my_saved_recipes(self):
        other = make_recipe(self.ram, "Dal Bhat")
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        SavedRecipe.objects.create(user=self.ram, recipe=other)
        response = self.client.get(self.url())
        self.assertContains(response, "Momo")
        self.assertNotContains(response, "Dal Bhat")

    def test_most_recently_saved_comes_first(self):
        titles = ["First", "Second", "Third"]
        for title in titles:
            SavedRecipe.objects.create(user=self.sita, recipe=make_recipe(self.ram, title))
        shown = [r.title for r in self.client.get(self.url()).context["recipes"]]
        self.assertEqual(shown, ["Third", "Second", "First"])

    def test_recipes_that_are_no_longer_approved_are_hidden(self):
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        Recipe.objects.filter(pk=self.recipe.pk).update(status=STATUS_REJECTED)
        self.assertNotContains(self.client.get(self.url()), "Momo")

    def test_twelve_per_page(self):
        for i in range(13):
            SavedRecipe.objects.create(user=self.sita, recipe=make_recipe(self.ram, f"Recipe {i}"))
        page1 = self.client.get(self.url()).context
        self.assertEqual(len(page1["recipes"]), 12)
        self.assertTrue(page1["page_obj"].has_next())
        self.assertEqual(len(self.client.get(self.url(2)).context["recipes"]), 1)


class SavedHelperTests(SavedBase):
    def test_is_saved(self):
        self.assertFalse(is_saved(self.sita, self.recipe))
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        self.assertTrue(is_saved(self.sita, self.recipe))
        self.assertFalse(is_saved(AnonymousUser(), self.recipe))

    def test_saved_ids_uses_one_query(self):
        other = make_recipe(self.ram, "Dal")
        SavedRecipe.objects.create(user=self.sita, recipe=self.recipe)
        SavedRecipe.objects.create(user=self.sita, recipe=other)
        with self.assertNumQueries(1):
            ids = saved_ids(self.sita)
        self.assertEqual(ids, {self.recipe.id, other.id})
        self.assertEqual(saved_ids(AnonymousUser()), set())

    def test_saved_recipes_for_visitor_is_empty(self):
        self.assertEqual(list(saved_recipes_for(AnonymousUser())), [])


@override_settings(TEMPLATES=TEST_TEMPLATES)
class SaveButtonTests(SavedBase):
    def render_button(self, user, is_saved):
        request = RequestFactory().get("/recipes/momo/")
        request.user = user
        return render_to_string(
            "accounts/_save_button.html",
            {"recipe": self.recipe, "is_saved": is_saved, "user": user},
            request=request,
        )

    def test_logged_in_user_sees_a_post_form(self):
        html = self.render_button(self.sita, False)
        self.assertIn('method="post"', html)
        self.assertIn(reverse("accounts:toggle_save", args=[self.recipe.slug]), html)
        self.assertIn("Save recipe", html)
        self.assertIn('value="/recipes/momo/"', html)

    def test_saved_state_is_shown(self):
        self.assertIn("Saved", self.render_button(self.sita, True))

    def test_visitor_sees_a_login_link_not_a_form(self):
        html = self.render_button(AnonymousUser(), False)
        self.assertNotIn("<form", html)
        self.assertIn("Log in to save", html)
        self.assertIn(reverse("accounts:login"), html)
