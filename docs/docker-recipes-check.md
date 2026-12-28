# Docker check for recipes (Member 2, Week 3 Day 2)

Goal: pull Member 1's Docker setup, run `docker compose up`, and confirm **recipes, uploads and media**
work in the container. Report any failure in chat the same day.

## 1. Get Docker onto your machine

```
git fetch origin
git switch develop          # or merge develop into your branch once Docker is on it
git pull origin develop
copy .env.example .env      (Mac/Linux: cp .env.example .env)
```

Fill in `.env` (a `SECRET_KEY`, `DEBUG`). Quote any value that contains `$`, or Docker reads it as a variable.
Then:

```
docker compose up --build
```

Wait for "Starting development server". Find the service name with `docker compose ps`
(shown as `<service>` below).

## 2. One command that checks the technical parts

In a second terminal:

```
docker compose exec <service> python manage.py createsuperuser
docker compose exec <service> python manage.py loaddata fixtures/sample_recipes.json
docker compose exec <service> python manage.py smoke_recipes
```

`smoke_recipes` checks migrations, sample data, the list and detail pages, that the media folder is writable,
a real image upload through the create form, and that the uploaded image URL is served. It removes its own
test user, recipe and file afterwards. Every line must say `[PASS]` (a `[SKIP]` for video is expected until Week 3 Day 4).
If a web server such as Nginx serves `/media/` for you, add `--skip-media-url`.

## 3. Check in the browser (http://localhost:8000)

| Step | Expect |
|---|---|
| `/recipes/` | Approved recipes, with images or the placeholder |
| Open `/recipes/chicken-momo/` | Detail page; view count goes up on reload |
| Log in, `/recipes/create/`, add ingredient and step rows, choose a small image | Recipe saved as pending; image shows on its page |
| Edit that recipe and replace the image | Old file replaced, recipe back to pending |
| `/admin/`, approve the recipe | It appears in `/recipes/` |
| `/admin/` reject a recipe with a reason | Owner sees the reason |
| Static files (CSS, JS, placeholder image) | Page is styled |

## 4. Check that data survives a restart

```
docker compose down          # do NOT add -v, that deletes the volumes
docker compose up
```

Your recipe, its image and your superuser must still be there. If they are gone, the `db.sqlite3` or `media/`
volume is not mounted.

## 5. Common problems

| Symptom | Likely cause and fix |
|---|---|
| `exec ... no such file or directory` or `exec format error` on start | Windows line endings (CRLF) in a shell script. Convert the script to LF; add `*.sh text eol=lf` to `.gitattributes` |
| Images upload but do not show (404 on `/media/...`) | `DEBUG` is off or no media route. `smoke_recipes` reports this as a FAIL |
| `Permission denied` writing to `media/` | The container user cannot write to the volume. Check volume ownership |
| Recipes or uploads vanish after restart | `db.sqlite3` or `media/` not in a volume |
| `DisallowedHost` | Add the host to `ALLOWED_HOSTS` in the environment |
| CSRF verification failed when logging in | Set `CSRF_TRUSTED_ORIGINS` for the host and port you use |
| `No module named PIL` or image errors | Pillow missing from `requirements.txt` |
| Port 8000 already in use | Change the left side of the port mapping, e.g. `8001:8000` |
| Large video uploads fail | A proxy or server limit; Django allows `RECIPE_VIDEO_MAX_MB` |

## 6. Report template (paste in chat)

```
Docker check (Member 2) - <date>
Setup: docker compose up --build   -> OK / FAILED
smoke_recipes: <n> passed, <n> failed   (paste the FAIL lines)
Browser checks: list / detail / create with image / edit / admin approve -> OK / <which failed>
Data after down + up: kept / lost
Error text or screenshot: <paste>
```
