"""
Shared test helper.

Other members own base.html, so account and payments tests render pages with a tiny
stand-in base.html. They then pass whether or not someone else's template is broken.

    from accounts.testing import TEST_TEMPLATES

    @override_settings(TEMPLATES=TEST_TEMPLATES)
    class MyPageTests(TestCase): ...
"""
from django.conf import settings

STUB_BASE = (
    "<html><head><title>{% block title %}{% endblock %}</title></head><body>"
    "{% for m in messages %}<p>{{ m }}</p>{% endfor %}"
    "{% block content %}{% endblock %}</body></html>"
)

TEST_TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [settings.BASE_DIR / "templates"],
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
            "loaders": [
                ("django.template.loaders.locmem.Loader", {"base.html": STUB_BASE}),
                "django.template.loaders.filesystem.Loader",
                "django.template.loaders.app_directories.Loader",
            ],
        },
    }
]
