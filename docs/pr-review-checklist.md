# Reviewing Member 3's pull request (Member 2, Week 3 Day 5)

The plan needs **at least 3 comments** from the reviewer, and the author replies to every one.
Member 3's work is the chef pages and the chef list and detail templates, plus the premium upgrade page,
so pay most attention to where their pages meet yours.

## 1. Run their branch (do not review from the diff alone)

```
git fetch origin
git switch -c review-m3 origin/<their-branch>      # the branch name shown on the pull request
pip install -r requirements.txt
python manage.py migrate
python manage.py test
python manage.py runserver
```

Go back to your own work afterwards with `git switch feature/recipes`.

## 2. Where their pages meet the recipes app

| Check | Look for |
|---|---|
| Field names | Templates use the real fields: `title`, `slug`, `image`, `cooking_time`, `location`, `season`, `author`, `status`, `view_count`. Location and season are shown with `get_location_display` and `get_season_display`, not the raw value |
| Links | Recipe cards link with `{% url 'recipes:detail' recipe.slug %}`; edit and delete use `recipes:edit` and `recipes:delete`; no hard-coded URLs |
| Images | A placeholder is shown when a recipe has no image |
| Selectors | Homepage and search call `recipes.selectors` (`top_recipe`, `popular_by_season`, `popular_by_location`, `search_recipes`), not their own `Recipe.objects` queries, so "approved only" is never forgotten |
| Search form | Parameters match `search_recipes(query, location, season, max_cooking_time, order)`; an empty or invalid cooking time is simply ignored; 12 per page; the paging links keep the filters; an empty state is shown |
| Detail page | Uses the context keys `recipe`, `ingredients`, `steps`, `is_owner`, `is_saved`, `can_watch_video`; the player appears only when `can_watch_video` is true |
| Your Uploads | Shows only the user's own recipes, with a status badge (pending, approved, rejected) and the rejection reason, and needs login |
| Visibility | No page lists or links to a pending or rejected recipe publicly |

## 3. Code and page standards

- Every template starts with `{% extends "base.html" %}` and uses its blocks; no old wrappers left over.
- No inline styles; alt text on images; a label on every form field; keyboard focus visible; enough contrast.
- Every POST form has `{% csrf_token %}`; logout is a POST.
- Every `{% url %}` name resolves (open each page, none raises `NoReverseMatch`).
- Check the pages at 375, 768 and 1280 px wide.
- No `.env`, keys, `db.sqlite3` or `media/` in the commit; the migration files are included if models changed.
- `python manage.py test` passes and CI is green.

## 4. Writing the comments

Aim for three or more that help, for example:

1. One thing that **works well** (so they know what to keep).
2. One **bug or mismatch** with steps to reproduce: the page, what you did, what you expected, what happened.
3. One **suggestion** (naming, a repeated block that could be an include, a missing empty state).

End with "Approve" or "Request changes" on the pull request.
