# Video rule change (Member 2): prepared on Week 3 Day 3, switched on Day 4 (done)

**Status after Day 4:** `can_watch_video` is wired into the detail view and the role tests run in stub or real mode (see `docs/role-test-plan.md`). The checklist below is kept for reference.

Today the video rule runs on Member 1's stub, which always says "no". When Member 1 makes the helpers real
(Day 3 push), the recipes code needs almost no change. This page lists exactly what to touch.

## Where the rule lives now

| File | What it does | Change on Day 4? |
|---|---|---|
| `accounts/permissions.py` (Member 1) | `can_upload_video(user)`: stub now, becomes `is_premium or is_chef or is_staff` | Member 1 only |
| `recipes/forms.py` | Video field exists only if the helper says yes; a posted video is rejected otherwise | No |
| `recipes/views.py` (create) | Safeguard: drops a video if the helper says no | No |
| `recipes/views_manage.py` (edit) | Safeguard: keeps the old video, accepts no new one | No |
| `recipes/video_access.py` (new) | `can_watch_video(user, recipe)`, **not used yet** | Wire into the detail view |
| `recipes/test_roles.py` | Tests with fake roles and a patched helper | Switch to real roles |

## The watching rule (confirm with Sujan first)

`can_watch_video` is ready with this proposed rule: a recipe without a video, nobody; an approved recipe, **everyone**
(browsing approved recipes is open to all roles, and the premium benefits are uploading video and booking chefs);
a pending or rejected recipe, only its author and staff. The author's premium status is never checked, so existing
videos stay visible after premium expires, as the decision log says.

Message to send in chat:
> Proposed can_watch_video: approved recipes' videos are watchable by everyone; pending/rejected only by the author and staff; premium expiry never hides an existing video. The detail page gets `can_watch_video` in its context. OK for your detail template?

## Day 4 checklist, in order

1. **Pull Member 1's real helpers.** Open `accounts/permissions.py`. Confirm `can_upload_video` is `is_premium(user) or is_chef(user) or user.is_staff`.
2. **Run `python manage.py test recipes` before changing anything.** It must still be green (the tests patch the helper).
3. **Try it by hand.** Run `python manage.py seed_demo_users`, then log in as each account (password `demo-pass-123`) and open `/recipes/create/`.
   Only `demo_premium`, `demo_chef` and `demo_admin` should see the video field; `demo_regular` and `demo_expired` should see the premium notice instead.
4. **Wire `can_watch_video` into the detail view** (`recipes/views.py`):
   ```python
   from .video_access import can_watch_video
   # inside recipe_detail, in the context dict:
   "can_watch_video": can_watch_video(request.user, recipe),
   ```
   Member 3's detail template shows the player when `can_watch_video` is true. If you use the simple template instead, add:
   ```html
   {% if can_watch_video %}<video controls src="{{ recipe.video.url }}"></video>{% endif %}
   ```
5. **Make the role tests use real data.** In `recipes/test_roles.py`, replace `make_user()` and delete the stub patch:
   ```python
   from datetime import timedelta
   from django.apps import apps
   from django.utils import timezone

   Subscription = apps.get_model("payments", "Subscription")
   ChefProfile = apps.get_model("chefs", "ChefProfile")

   def make_user(role):
       user = User.objects.create_user(f"{role}_user", password="pw",
                                       is_staff=(role == "admin"), is_superuser=(role == "admin"))
       now = timezone.now()
       if role == "premium":
           Subscription.objects.create(user=user, starts_at=now - timedelta(days=5),
                                       expires_at=now + timedelta(days=25), status="active")
       elif role == "expired":
           Subscription.objects.create(user=user, starts_at=now - timedelta(days=40),
                                       expires_at=now - timedelta(days=10), status="expired")
       elif role == "chef":
           ChefProfile.objects.create(user=user, bio="Test", specialties="Test", experience_years=3,
                                      service_area="Test", status="approved")
       return user
   ```
   Then delete `_role_of`, `stub_phase_can_upload_video` and the `mock.patch(...)` lines in `RolesBase.setUp()`.
   Check the field names against the real models first.
6. **Switch on the skipped tests** at the bottom of `test_roles.py` (see `docs/role-test-plan.md`), and add one test that
   the detail page passes `can_watch_video` (true for an approved video, false for a visitor on a pending one).
7. **Leave `test_video.py` as it is.** It patches the helper on purpose, because it tests the validation, not the role.
8. **Update `docs/decisions.md`** with the watching rule and the real video size limit.

## Test accounts

`python manage.py seed_demo_users` creates `demo_regular`, `demo_premium` (active subscription), `demo_expired`
(subscription ended), `demo_chef` (approved ChefProfile) and `demo_admin`. It skips the subscription or chef part,
and says so, until Member 1's `Subscription` and Member 3's `ChefProfile` are on your branch; run it again after
you pull them. It refuses to run when `DEBUG` is off (it sets a known password), so never use it on a real site.
