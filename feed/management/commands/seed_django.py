from django.core.management.base import BaseCommand

from feed.models import Card, Deck

C, Q, B = 'concept', 'quiz', 'bug'

CARDS = [
 # kind, title, body, code, choices, answer, explanation
 (C, 'The request lifecycle',
  'Browser → WSGI/ASGI server → middleware (in) → URL resolver (urls.py) → view → (models/ORM, templates or serializers) → response → middleware (out).',
  '', [], None,
  'When debugging, ask: did the request reach the right URL? Did the view run? Did the data layer return what I expect? Did the template/serializer render it? Bugs live at these hand-offs.'),
 (C, 'urls.py: path() and include()',
  'path("route", view, name="x") maps a URL to a view. include("app.urls") mounts another urls.py under a prefix. Order matters: the first match wins.',
  "urlpatterns = [\n    path('admin/', admin.site.urls),\n    path('shop/', include('shop.urls')),\n]",
  [], None,
  'A 404 on a URL you "know" exists is usually a missing include(), a wrong prefix, or an earlier pattern matching first.'),
 (C, 'Model, QuerySet, Manager',
  'A Model class = a DB table. Model.objects is the default Manager. Calling .filter()/.all() returns a lazy QuerySet — no SQL runs until you iterate, slice, len(), list() or bool() it.',
  "qs = Book.objects.filter(price__lt=10)   # no query yet\nfor b in qs: ...                           # query runs here",
  [], None, 'Laziness explains why a queryset can be chained cheaply, and why N+1 bugs hide in loops.'),
 (Q, 'makemigrations vs migrate',
  'You added a field to a model. What do the two commands do?', '',
  ['makemigrations applies SQL; migrate writes files',
   'makemigrations writes migration files; migrate applies them to the DB',
   'They do the same thing',
   'migrate edits models.py'], 1,
  'makemigrations detects model changes and generates migration files. migrate runs unapplied migrations against the database. Forgetting migrate gives "no such column/table" errors.'),
 (Q, 'null=True vs blank=True',
  'Which statement is correct?', '',
  ['null=True is DB-level (stores NULL); blank=True is validation-level (form may be empty)',
   'blank=True stores NULL in the DB',
   'null=True affects forms only',
   'They are aliases'], 0,
  'null controls the database column. blank controls validation (forms/admin/serializers). For CharField, prefer blank=True without null=True (empty string is the "no value").'),
 (Q, 'get() vs filter()',
  'Book.objects.get(title="X") — what can go wrong that filter() would not?', '',
  ['Nothing, they are identical',
   'get() raises DoesNotExist (0 rows) or MultipleObjectsReturned (2+ rows)',
   'get() returns a list',
   'get() ignores the WHERE clause'], 1,
  'get() expects exactly one row. filter() returns a (possibly empty) QuerySet. Use filter().first() or get_object_or_404 when the row may not exist.'),
 (B, 'Bug: NoReverseMatch',
  'This template raises NoReverseMatch. Why?',
  "# urls.py\napp_name = 'shop'\nurlpatterns = [path('item/<int:pk>/', views.item, name='item')]\n\n# template\n<a href=\"{% url 'item' item.pk %}\">View</a>",
  ["The pk is a string", "With app_name set, the name must be namespaced: 'shop:item'", "path() cannot take <int:pk>", "Templates cannot use {% url %}"], 1,
  'When urls.py defines app_name, reverse names are namespaced: {% url "shop:item" pk %}. Also check argument count/types match the route.'),
 (B, 'Bug: N+1 queries',
  'This page is slow with many books. What is the problem?',
  "books = Book.objects.all()\nfor b in books:\n    print(b.author.name)   # author is a ForeignKey",
  ["Missing index on name", "One extra query per book to load author — use select_related('author')", "all() loads too much — use values()", "print is slow"], 1,
  'Accessing a ForeignKey in a loop triggers a query per row (N+1). select_related (FK/one-to-one, SQL JOIN) or prefetch_related (reverse FK/M2M, 2 queries) fixes it.'),
 (B, 'Bug: 403 CSRF on POST',
  'A POST from your HTML form returns 403 "CSRF verification failed". Most likely cause?',
  '<form method="post" action="/save/">\n  <input name="title">\n  <button>Save</button>\n</form>',
  ["Missing {% csrf_token %} inside the form", "method should be GET", "action needs https", "Form needs enctype"], 0,
  'Django\'s CsrfViewMiddleware rejects unsafe-method requests without the token. Add {% csrf_token %} in the form (for fetch/AJAX send the X-CSRFToken header).'),
 (B, 'Bug: IntegrityError NOT NULL',
  'Creating a Comment raises: IntegrityError: NOT NULL constraint failed: blog_comment.post_id. Why?',
  "class Comment(models.Model):\n    post = models.ForeignKey(Post, on_delete=models.CASCADE)\n    text = models.TextField()\n\nComment.objects.create(text='hi')",
  ["text is too short", "post is required (null=False) but wasn't provided", "CASCADE is invalid here", "Comment needs a primary key"], 1,
  'A ForeignKey is NOT NULL by default. Pass post=..., or make the field null=True (and blank=True for forms) if it is truly optional.'),
 (B, 'Bug: TemplateDoesNotExist',
  'Your view calls render(request, "list.html") but gets TemplateDoesNotExist. Common cause?',
  "# app layout\nshop/\n  templates/\n    list.html\n# settings.py INSTALLED_APPS has no 'shop'",
  ["HTML files must be in /static/", "App isn't in INSTALLED_APPS (so its templates dir isn't searched), or the file isn't in templates/<app>/", "render() needs a context dict", "DEBUG must be False"], 1,
  'The app-directories loader only searches apps listed in INSTALLED_APPS. Convention: shop/templates/shop/list.html and render(request, "shop/list.html") to avoid name clashes.'),
 (C, 'Reading a traceback',
  'Read from the BOTTOM up: the last line is the exception type and message; the frame just above it is where it was raised. Then find the first frame that is YOUR code.',
  '', [], None,
  'Library frames in the middle are rarely the bug. Your code calling a library wrongly usually is.'),
 (C, 'Debugging toolkit',
  'python manage.py shell to poke at models; print(qs.query) to see the SQL; manage.py check for config errors; write a failing test (TestCase + self.client.get) to reproduce, then fix.',
  "python manage.py shell\n>>> from shop.models import Book\n>>> print(Book.objects.filter(price__lt=10).query)",
  [], None, 'Reproduce first, then change code. A failing test is the fastest way to confirm a fix.'),
 (Q, 'Which layer returns the HTTP response?',
  'In a function-based view, what must the view return?', '',
  ['A dict', 'An HttpResponse (or subclass such as JsonResponse / render() result)', 'A QuerySet', 'A template name string'], 1,
  'Views take an HttpRequest and return an HttpResponse. render(), redirect(), JsonResponse are shortcuts that build one.'),
 (Q, 'DRF: Serializer vs ViewSet',
  'In Django REST Framework, what does a Serializer do?', '',
  ['Routes URLs', 'Converts model instances to/from JSON-able data and validates input', 'Runs migrations', 'Handles authentication only'], 1,
  'Serializers translate between Python objects/querysets and primitive data, and validate incoming data. ViewSets handle the request logic; Routers generate URLs.'),
 (Q, 'select_related vs prefetch_related',
  'Which fits a reverse relation (author.book_set) or ManyToMany?', '',
  ['select_related', 'prefetch_related', 'Neither', 'both are identical'], 1,
  'select_related does a SQL JOIN (forward FK / one-to-one). prefetch_related runs a separate query and joins in Python (reverse FK, M2M).'),
 (C, 'Settings that bite',
  'INSTALLED_APPS (register your app), DATABASES, TEMPLATES DIRS, STATIC_URL, ALLOWED_HOSTS (required when DEBUG=False), MIDDLEWARE order (it runs top-down on request, bottom-up on response).',
  '', [], None, 'Many "it works locally" bugs are settings: missing app, wrong host, or middleware order.'),
]


class Command(BaseCommand):
    help = 'Load the starter Django deck (idempotent).'

    def handle(self, *args, **opts):
        deck, _ = Deck.objects.get_or_create(name='Django Basics')
        n = 0
        for kind, title, body, code, choices, answer, expl in CARDS:
            _, made = Card.objects.get_or_create(
                deck=deck, title=title,
                defaults=dict(kind=kind, body=body, code=code, choices=choices,
                              answer=answer, explanation=expl))
            n += made
        self.stdout.write(self.style.SUCCESS(f'{n} new cards ({len(CARDS)} total in deck)'))
