"""A tiny URLconf used only by the tests, so the new gates can be exercised through the real middleware."""
from django.http import HttpResponse
from django.urls import include, path
from django.views import View

from .permissions import ChefRequiredMixin, PremiumRequiredMixin, chef_required, premium_required


@premium_required
def premium_page(request):
    return HttpResponse("premium ok")


@chef_required
def chef_page(request):
    return HttpResponse("chef ok")


class PremiumView(PremiumRequiredMixin, View):
    def get(self, request):
        return HttpResponse("premium ok")


class ChefView(ChefRequiredMixin, View):
    def get(self, request):
        return HttpResponse("chef ok")


urlpatterns = [
    path("premium/", premium_page),
    path("chef/", chef_page),
    path("premium-class/", PremiumView.as_view()),
    path("chef-class/", ChefView.as_view()),
    path("accounts/", include("accounts.urls")),
    path("payments/", include("payments.urls")),
]
