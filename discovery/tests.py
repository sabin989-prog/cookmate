from django.test import TestCase
from django.urls import reverse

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