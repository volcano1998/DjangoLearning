# Django Swipe

A swipe-style, lesson-based app for learning Django: teach cards, then check questions, with spaced-repetition review and an "Ask AI" tutor (via OpenRouter).

## Run
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # then put your OpenRouter key in .env
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_path
.venv/bin/python manage.py runserver
```
Open http://127.0.0.1:8000
