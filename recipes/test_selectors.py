from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from unittest import skipUnless

from . import selectors
from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import RecipeIngredient
from .tests import make_recipe

User = get_user_model()

try:  # Member 1's model; the saves-based tests run once it exists.
    SavedRecipe = apps.get_model("accounts", "SavedRecipe")
except LookupError:
    SavedRecipe = None


def titles(recipes):
    return [recipe.title for recipe in recipes]


class SelectorTestBase(TestCase):
    def setUp(self):
        self.author = User.objects.create_user("author", password="pw")

    def recipe(self, title, status=STATUS_APPROVED, **kwargs):
        return make_recipe(self.author, title, status, **kwargs)


class ApprovedAndPopularTests(SelectorTestBase):
    def test_approved_recipes_excludes_pending_and_rejected(self):
        self.recipe("Visible")
        self.recipe("Hidden pending", STATUS_PENDING)
        self.recipe("Hidden rejected", STATUS_REJECTED)
        self.assertEqual(titles(selectors.approved_recipes()), ["Visible"])

    def test_popular_orders_by_views_when_there_are_no_saves(self):
        self.recipe("Quiet", view_count=1)
        self.recipe("Loud", view_count=50)
        self.recipe("Middle", view_count=10)
        self.assertEqual(titles(selectors.popular_recipes()), ["Loud", "Middle", "Quiet"])

    def test_popular_breaks_ties_by_newest(self):
        self.recipe("Older", view_count=5)
        self.recipe("Newer", view_count=5)
        self.assertEqual(titles(selectors.popular_recipes()), ["Newer", "Older"])

    def test_popular_never_includes_unapproved_recipes(self):
        self.recipe("Public", view_count=1)
        self.recipe("Secret", STATUS_PENDING, view_count=999)
        self.assertEqual(titles(selectors.popular_recipes()), ["Public"])

    def test_every_recipe_has_a_save_count(self):
        self.recipe("One")
        self.assertEqual(selectors.top_recipe().save_count, 0)

    def test_top_recipe_is_the_most_popular_or_none(self):
        self.assertIsNone(selectors.top_recipe())
        self.recipe("Small", view_count=2)
        self.recipe("Big", view_count=20)
        self.assertEqual(selectors.top_recipe().title, "Big")

    def test_popular_by_season_and_location_filter_and_limit(self):
        self.recipe("Winter hills", season="winter", location="hills", view_count=3)
        self.recipe("Winter terai", season="winter", location="terai", view_count=9)
        self.recipe("Summer hills", season="summer", location="hills", view_count=7)
        self.recipe("Winter pending", STATUS_PENDING, season="winter", view_count=99)
        self.assertEqual(titles(selectors.popular_by_season("winter")), ["Winter terai", "Winter hills"])
        self.assertEqual(titles(selectors.popular_by_season("winter", limit=1)), ["Winter terai"])
        self.assertEqual(titles(selectors.popular_by_location("hills")), ["Summer hills", "Winter hills"])
        self.assertEqual(titles(selectors.popular_by_season("monsoon")), [])


class SearchTests(SelectorTestBase):
    def setUp(self):
        super().setUp()
        self.momo = self.recipe("Chicken Momo", description="Steamed dumplings",
                                location="kathmandu_valley", season="all_year", cooking_time=90)
        self.dal = self.recipe("Dal Bhat", description="Lentil soup with rice",
                               location="terai", season="summer", cooking_time=45)
        self.soup = self.recipe("Gundruk Soup", description="Fermented greens",
                                location="hills", season="winter", cooking_time=30)
        self.hidden = self.recipe("Pending Momo", STATUS_PENDING, description="Momo secret")
        for recipe, name in ((self.momo, "Minced chicken"), (self.momo, "Chicken stock"),
                             (self.dal, "Lentils"), (self.soup, "Gundruk")):
            RecipeIngredient.objects.create(recipe=recipe, name=name, quantity="1")

    def test_no_filters_returns_all_approved_newest_first(self):
        self.assertEqual(titles(selectors.search_recipes()), ["Gundruk Soup", "Dal Bhat", "Chicken Momo"])

    def test_matches_title_description_and_ingredient_case_insensitively(self):
        self.assertEqual(titles(selectors.search_recipes("momo")), ["Chicken Momo"])
        self.assertEqual(titles(selectors.search_recipes("DUMPLINGS")), ["Chicken Momo"])
        self.assertEqual(titles(selectors.search_recipes("lentils")), ["Dal Bhat"])  # ingredient and description

    def test_ingredient_matches_do_not_duplicate_recipes(self):
        # Chicken Momo has two ingredients containing "chicken" (plus the title).
        self.assertEqual(titles(selectors.search_recipes("chicken")), ["Chicken Momo"])

    def test_every_word_must_match(self):
        self.assertEqual(titles(selectors.search_recipes("chicken dumplings")), ["Chicken Momo"])
        self.assertEqual(titles(selectors.search_recipes("chicken soup")), [])

    def test_search_never_returns_unapproved_recipes(self):
        self.assertNotIn("Pending Momo", titles(selectors.search_recipes("momo")))
        self.assertNotIn("Pending Momo", titles(selectors.search_recipes("secret")))

    def test_filters_by_location_and_season(self):
        self.assertEqual(titles(selectors.search_recipes(location="hills")), ["Gundruk Soup"])
        self.assertEqual(titles(selectors.search_recipes(season="summer")), ["Dal Bhat"])
        self.assertEqual(titles(selectors.search_recipes(location="hills", season="summer")), [])

    def test_max_cooking_time_is_inclusive_and_forgiving(self):
        self.assertEqual(titles(selectors.search_recipes(max_cooking_time=45)), ["Gundruk Soup", "Dal Bhat"])
        self.assertEqual(titles(selectors.search_recipes(max_cooking_time="30")), ["Gundruk Soup"])
        for ignored in ("", None, "abc", 0, -5):
            self.assertEqual(len(selectors.search_recipes(max_cooking_time=ignored)), 3, ignored)

    def test_text_and_filters_combine(self):
        self.assertEqual(titles(selectors.search_recipes("soup", max_cooking_time=40)), ["Gundruk Soup"])
        self.assertEqual(titles(selectors.search_recipes("soup", max_cooking_time=10)), [])

    def test_order_can_be_popular(self):
        self.dal.view_count = 500
        self.dal.save()
        self.assertEqual(titles(selectors.search_recipes(order="popular"))[0], "Dal Bhat")

    def test_odd_queries_do_not_crash(self):
        for query in ("", "   ", "%", "'; DROP TABLE", "a " * 500):
            list(selectors.search_recipes(query))


@skipUnless(SavedRecipe is not None, "SavedRecipe (Member 1) is not in the project yet")
class SavesPopularityTests(SelectorTestBase):
    def save(self, recipe, count):
        for number in range(count):
            fan = User.objects.create_user(f"fan-{recipe.pk}-{number}", password="pw")
            SavedRecipe.objects.create(user=fan, recipe=recipe)

    def test_saves_outrank_views(self):
        many_views = self.recipe("Many views", view_count=500)
        many_saves = self.recipe("Many saves", view_count=1)
        self.save(many_saves, 3)
        self.save(many_views, 1)
        self.assertEqual(titles(selectors.popular_recipes()), ["Many saves", "Many views"])
        self.assertEqual(selectors.top_recipe().save_count, 3)

    def test_views_break_ties_between_equal_saves(self):
        a = self.recipe("A", view_count=5)
        b = self.recipe("B", view_count=50)
        self.save(a, 2)
        self.save(b, 2)
        self.assertEqual(titles(selectors.popular_recipes()), ["B", "A"])

    def test_search_by_popularity_does_not_inflate_counts_with_ingredient_matches(self):
        recipe = self.recipe("Chicken soup")
        for name in ("Chicken", "Chicken stock", "Chicken fat"):
            RecipeIngredient.objects.create(recipe=recipe, name=name, quantity="1")
        self.save(recipe, 2)
        result = list(selectors.search_recipes("chicken", order="popular"))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].save_count, 2)
