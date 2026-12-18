# CookMate

A recipe-sharing and discovery website built with Django. Users submit recipes, a Super Admin approves them, and visitors browse, search and save approved recipes. Premium users (paid through eSewa) and chefs can upload recipe videos, and premium users can request a chef to cook at their location.

> This README is a skeleton. Each member adds their section during Week 1 and the team completes it before submission.

## Requirements

- Python 3.10 or newer
- Git

## Setup

```bash
git clone <repository-url>
cd cookmate

python -m venv venv
# Windows:  venv\Scripts\activate
# macOS/Linux:  source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env        # Windows: copy .env.example .env
# open .env and set SECRET_KEY (any long random string)

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/ (home) and http://127.0.0.1:8000/admin/ (admin).

To generate a secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

## Project structure

```
cookmate/
  manage.py
  cookmate/        settings and root URLs
  accounts/        users, profiles, permissions, saved recipes   (Member 1)
  payments/        premium subscription and eSewa                (Member 1)
  recipes/         recipes, ingredients, steps, moderation       (Member 2)
  discovery/       homepage, search, shared UI                   (Member 3)
  chefs/           chef profiles and bookings                    (Member 3)
  templates/       base.html and app template folders
  static/          css, js, shared images
  media/           uploaded files (not committed)
  fixtures/        sample data (sample_recipes.json)
  docs/            decisions.md, ER diagram, user guide
```

## Team and ownership

| Member | Owns |
|---|---|
| Member 1 | `accounts`, `payments`, CI, Docker, README |
| Member 2 | `recipes` |
| Member 3 | `discovery`, `chefs`, shared templates |

All shared decisions are in [docs/decisions.md](docs/decisions.md).

## Git workflow

- `main`: stable versions. `develop`: integration branch, always runnable.
- One branch per member: `feature/accounts`, `feature/recipes`, `feature/discovery`.
- Pull `develop` at the start of every session; push your branch at the end.
- Merge into `develop` through a pull request reviewed by one teammate.
- Never commit `.env`, secrets, `db.sqlite3` or `media/`.

## Running tests

```bash
python manage.py test
```

## Accounts (Member 1)

Registration, login, logout and the user profile. Access checks for every other app live in `accounts/permissions.py`.

### URLs

| URL | Name | Who | What it does |
|---|---|---|---|
| `/accounts/register/` | `accounts:register` | Anyone | Create an account (username, email, password); logs the user in |
| `/accounts/login/` | `accounts:login` | Anyone | Log in; supports `?next=` |
| `/accounts/logout/` | `accounts:logout` | Logged in | Log out. **POST only**: use a form with `{% csrf_token %}`, not a link |
| `/accounts/profile/` | `accounts:profile` | Logged in | Shows username, email, bio and profile picture |

Every new user (including users made in the admin) gets a `UserProfile` automatically.

### Setup notes

```bash
python manage.py migrate
python manage.py createsuperuser     # each member creates their own; the database is not shared
python manage.py test accounts
```

Login and registration send the user to `LOGIN_REDIRECT_URL`; logout goes to `LOGOUT_REDIRECT_URL` (both in `cookmate/settings.py`).
Password reset by email and profile editing are added in Week 2.

### How other apps check the current user

Import from `accounts.permissions`. Do not write your own checks.

```python
from accounts.permissions import login_required, staff_required, owner_required, is_premium, is_chef

@login_required                                   # anonymous -> login page
def recipe_create(request): ...

@staff_required                                   # non-staff -> 403
def review_list(request): ...

@owner_required(Recipe, owner_field="author", url_kwarg="slug", lookup_field="slug")
def recipe_edit(request, slug): ...               # not the owner -> 403
```

Class-based views use `StaffRequiredMixin` and `OwnerRequiredMixin`. `is_premium`, `is_chef` and `can_upload_video` always return `False` until Week 3.
Full details and examples: [docs/accounts-helpers.md](docs/accounts-helpers.md).

## Sections to be added by each member

- Recipes: models and moderation notes (Member 2, Week 4)
- Discovery: pages and template blocks (Member 3, Week 4)
- Docker: how to run with `docker compose` (Member 1, Week 3)
