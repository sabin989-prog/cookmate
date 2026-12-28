# Role Test Plan (Member 2, Week 3 Day 1)

Roles: **visitor**, **regular**, **premium**, **expired** (premium that has run out), **chef**, **admin**.
Every rule is enforced in the view and the form, so each row below has a test.

## Expected behaviour

| Action | Visitor | Regular | Premium | Expired | Chef | Admin |
|---|---|---|---|---|---|---|
| Browse and search approved recipes | Yes | Yes | Yes | Yes | Yes | Yes |
| Open an approved recipe | Yes | Yes | Yes | Yes | Yes | Yes |
| Open someone else's pending or rejected recipe | 404 | 404 | 404 | 404 | 404 | Yes |
| Submit a recipe with image and text (starts pending) | Login page | Yes | Yes | Yes | Yes | Yes |
| Video field shown / video upload allowed | No | No | **Yes** | No | **Yes** | **Yes** |
| Existing video stays after premium expires | n/a | n/a | n/a | **Yes** | n/a | n/a |
| Edit or delete **own** recipe | Login page | Yes | Yes | Yes | Yes | Yes |
| Edit or delete **someone else's** recipe | Login page | 403 | 403 | 403 | 403 | 403 (use the admin panel) |
| Approve or reject recipes (admin actions) | No | No | No | No | No | **Yes** |

Rules behind the table: `can_upload_video = premium or chef or staff`. Premium, chef and admin recipes are
moderated like everyone else's. Editing an approved recipe sends it back to pending.

## Where each test lives

| Test file | Covers | Status |
|---|---|---|
| `recipes/test_roles.py` | Every row above, all six roles | Written now, runs against the stubs |
| `recipes/test_video.py` | Video validation (type, size, header) | Done in Week 2 |
| `recipes/test_manage.py` | Edit and delete for the owner | Done in Week 2 |
| `recipes/test_moderation.py` | Approve and reject admin actions | Done in Week 2 |

## Stub phase now, real helpers later

Member 1's `is_premium`, `is_chef` and `can_upload_video` return False until Week 3 Day 3. So `test_roles.py`
gives each test user a role and patches `can_upload_video` with the rule above. The skipped tests at the
bottom of the file are the remaining list, switched on as each piece lands:

| Skipped test | Switch on when |
|---|---|
| Premium comes from an active subscription | Day 3, Member 1's Subscription model and real `is_premium` |
| Expired subscription is not premium | Day 3 |
| Only an approved ChefProfile is a chef | Day 3, Member 3's ChefProfile and real `is_chef` |
| `can_upload_video` follows premium, chef or staff | Day 4, video rule wired to the real helpers |
| Video shown only to allowed viewers | Day 4, after agreeing `can_watch_video` with Member 3 |
| Admin can approve and reject video recipes | Day 5 |

On Day 4, change `make_user()` to create real Subscription and ChefProfile rows and delete the patch in
`RolesBase.setUp()`. The expectations stay the same.

## Open question to settle with Member 3 (Day 4)

Who may **watch** a video? Existing videos stay visible after premium expires (decision log). Agree whether
other visitors, regular users and owners can watch, then set `can_watch_video` for the detail page.

## Smoke check: recipes still work with `runserver`

```
python manage.py check
python manage.py migrate
python manage.py loaddata fixtures/sample_recipes.json
python manage.py test recipes
python manage.py runserver
```

Then open these and compare:

| URL | Expect |
|---|---|
| `/recipes/` | Approved recipes only |
| `/recipes/chicken-momo/` | Detail page, view count goes up on reload |
| `/recipes/corn-bhatmas-sadeko/` (logged out) | 404 (pending) |
| `/recipes/create/` (logged out) | Login page |
| `/recipes/create/` (logged in) | Form with ingredient and step rows, no video field |
| `/recipes/<your-recipe>/edit/` | Edit form; saving sets it back to pending |
| `/admin/` approve and reject actions | Status changes, reason shown to the author |
