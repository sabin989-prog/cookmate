from django.shortcuts import render


def upgrade(request):
    """
    Premium upgrade page.

    Placeholder for Week 1-2: it shows Member 3's layout (templates/discovery/upgrade.html).
    The eSewa payment flow is added to this app in Week 3.
    """
    return render(request, "discovery/upgrade.html")
