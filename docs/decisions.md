# CookMate Decision Log

Agreed at the Day 1 kickoff. Do not change a decision without telling the whole team and updating this file.

## Product decisions

| Question | Decision |
|---|---|
| User model | Django's built-in `User` (no custom user model) |
| Recipe URL identifier | Unique slug generated from the title (`recipes:detail`) |
| Editing an approved recipe | Status resets to `pending` |
| Rejected recipes | Optional `rejection_reason` shown to the author; the author can edit and resubmit (status returns to `pending`) |
| Deleting a user | Users are deactivated, never deleted (`author` uses `on_delete=CASCADE` as a fallback) |
| Ingredients | One row per ingredient: free-text `name` and `quantity` |
| Steps | Ordered by `step_number`, edited with an inline formset |
| Search fields | Title, description, ingredient name |
| Filters | Location, season, maximum cooking time |
| Pagination | 12 recipes per page; every list page has an empty-state message |
| Location and season values | Fixed choices in `recipes/choices.py` |
| Image rules | JPG, PNG or WebP, max 2 MB, placeholder image if missing |
| Video rules | MP4 or WebM, max 50 MB, checked on the server (built in Week 2) |
| Profile picture | JPG, PNG or WebP, max 2 MB, default avatar if missing |
| Password reset | Django's built-in reset views; console email in development, SMTP from environment in production |
| Popularity score | Number of saves; `view_count` is the tiebreaker |

## Roles, premium and chefs

| Question | Decision |
|---|---|
| Roles | Regular user, premium user, chef, Super Admin |
| Premium plan | One plan, 30 days per payment, price in settings (`PREMIUM_PRICE_NPR`); paid through eSewa |
| Premium expiry | Existing videos stay visible; new video uploads are blocked until renewal |
| Who can upload video | Premium users, approved chefs and staff only; regular users upload image and text only |
| Becoming a chef | A user applies; the Super Admin approves or rejects |
| Chef recipes | Still go through moderation |
| Who can book a chef | Premium users only; one chef per booking request |
| Booking statuses | `requested`, `accepted`, `declined`, `cancelled`, `completed` |
| Booking payment | Not handled by the site in the MVP (agreed between customer and chef) |
| Booking privacy | Only the customer, the chosen chef and the admin can see a booking and its address |
| Role helpers | `is_premium`, `is_chef`, `can_upload_video` in `accounts/permissions.py`; stubs return `False` until Week 3 |
| eSewa | Sandbox (test) credentials only during development; keys live in environment variables |
| Docker | Added at the start of Week 3; SQLite in a volume |

## Status values

`pending` (default), `approved`, `rejected`.

## App and model ownership

| App | Owner | Models |
|---|---|---|
| `accounts` | Member 1 | UserProfile, SavedRecipe |
| `payments` | Member 1 | Subscription, Payment |
| `recipes` | Member 2 | Recipe, RecipeIngredient, RecipeStep |
| `discovery` | Member 3 | (templates, views, selectors use) |
| `chefs` | Member 3 | ChefProfile, ChefBooking |

Only Member 2 edits `recipes/models.py`. Only Member 1 edits `accounts/permissions.py`. Any ForeignKey to another app's model is agreed with that app's owner first. Root `urls.py` and `settings.py` are changed only by agreement.

## URL names

`home`, `accounts:register`, `accounts:login`, `accounts:logout`, `accounts:profile`, `accounts:profile_edit`, `accounts:saved`, `accounts:toggle_save`, `recipes:list`, `recipes:detail`, `recipes:create`, `recipes:edit`, `recipes:delete`, `recipes:my_uploads`, `discovery:search`, `payments:upgrade`, `payments:status`, `chefs:list`, `chefs:detail`, `chefs:apply`, `chefs:book`, `chefs:my_bookings`, `chefs:dashboard`.

## Template context keys

- List pages: `recipes` (page object)
- Recipe detail: `recipe`, `ingredients`, `steps`, `is_owner`, `is_saved`, `can_watch_video`
- Homepage: `top_recipe`, `popular_by_location`, `popular_by_season`
- Navbar: `is_premium`, `is_chef`

## Git rules

- `main` is stable; `develop` is the integration branch and must always run.
- Branches: `feature/accounts`, `feature/recipes`, `feature/discovery`.
- Merge into `develop` through pull requests with one reviewer.
- Commit after each small working step; push to your own branch; run tests before every push.
- Never commit `.env`, `SECRET_KEY`, passwords, `db.sqlite3` or `media/`.
