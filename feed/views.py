import json

from django.http import (HttpResponse, JsonResponse, StreamingHttpResponse)
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import ai
from django.db.models import Q

from .models import Card, Deck, Lesson, Review


def index(request):
    return render(request, 'feed/index.html')


def _ids(request):
    return [int(i) for i in request.GET.get('exclude', '').split(',') if i.isdigit()]


def _path(exclude, lesson_order=None):
    """Cards of one lesson in order (teach -> check) plus a 'done' marker.

    lesson_order=None: resume at the first lesson with unfinished cards.
    lesson_order=N:    serve lesson N in full (used for revisiting / sequential flow).
    Returns (items, finished, order_served).
    """
    base = Card.objects.filter(lesson__isnull=False, deck__hidden=False)
    if lesson_order is None:
        first = (base.filter(review__isnull=True).exclude(id__in=exclude)
                 .select_related('lesson').order_by('lesson__order', 'position').first())
        lesson = first.lesson if first else None
        qs = base.filter(lesson=lesson, review__isnull=True).exclude(id__in=exclude) if lesson else None
    else:
        lesson = Lesson.objects.filter(order=lesson_order).first()
        qs = base.filter(lesson=lesson) if lesson else None
    if lesson is None:
        return [], True, None
    all_ids = list(Card.objects.filter(lesson=lesson).order_by('position')
                   .values_list('id', flat=True))
    out = []
    for c in qs.select_related('deck').order_by('position'):
        d = c.to_dict()
        d['lesson'] = {'order': lesson.order, 'title': lesson.title,
                       'step': all_ids.index(c.id) + 1, 'steps': len(all_ids)}
        out.append(d)
    nxt = Lesson.objects.filter(order__gt=lesson.order).first()
    out.append({'kind': 'done', 'lesson': {'order': lesson.order, 'title': lesson.title},
                'next': nxt.title if nxt else None,
                'quiz_total': Card.objects.filter(lesson=lesson, kind='quiz').count()})
    return out, False, lesson.order


def _review(exclude, n):
    """Spaced repetition: due question cards first, then your own (non-path) notes."""
    pool = Card.objects.filter(deck__hidden=False).exclude(id__in=exclude)
    pool = pool.filter(Q(kind='quiz') | Q(lesson__isnull=True))
    picked = list(pool.filter(review__due__lte=timezone.now()).order_by('review__due')[:n])
    if len(picked) < n:  # unseen custom notes
        picked += list(pool.filter(review__isnull=True, lesson__isnull=True)
                       .exclude(id__in=[c.id for c in picked]).order_by('?')[:n - len(picked)])
    if not picked:       # nothing due: free practice on anything you've seen
        picked = list(pool.filter(review__isnull=False).order_by('?')[:n])
    return [c.to_dict() for c in picked]


@require_GET
def cards(request):
    exclude = _ids(request)
    if request.GET.get('mode') == 'review':
        return JsonResponse({'cards': _review(exclude, min(int(request.GET.get('n', 8)), 30)),
                             'finished': False})
    lo = request.GET.get('lesson')
    items, finished, served = _path(exclude, int(lo) if lo and lo.isdigit() else None)
    return JsonResponse({'cards': items, 'finished': finished, 'lesson_order': served})


@require_GET
def outline(request):
    """Per-lesson progress for the outline drawer."""
    out, resume = [], None
    total_cards = done_cards = quiz_total = quiz_right = 0
    for l in Lesson.objects.all():
        cs = Card.objects.filter(lesson=l, deck__hidden=False)
        total = cs.count()
        done = cs.filter(review__isnull=False).count()
        qt = cs.filter(kind='quiz').count()
        qr = cs.filter(kind='quiz', review__box__gte=1).count()
        complete = total > 0 and done == total
        if resume is None and not complete:
            resume = l.order
        out.append({'order': l.order, 'title': l.title, 'total': total, 'done': done,
                    'quiz_total': qt, 'quiz_right': qr, 'complete': complete})
        total_cards += total; done_cards += done; quiz_total += qt; quiz_right += qr
    return JsonResponse({'lessons': out, 'resume': resume, 'total_cards': total_cards,
                         'done_cards': done_cards, 'quiz_total': quiz_total,
                         'quiz_right': quiz_right})


@require_POST
def review(request):
    data = json.loads(request.body)
    card = get_object_or_404(Card, id=data['card_id'])
    rev, _ = Review.objects.get_or_create(card=card)
    rev.record(bool(data['correct']))
    return JsonResponse({'box': rev.box})


@require_GET
def stats(request):
    reviews = Review.objects.all()
    return JsonResponse({
        'total_cards': Card.objects.count(),
        'seen_cards': reviews.count(),
        'mastered': reviews.filter(box__gte=3).count(),
        'due': reviews.filter(due__lte=timezone.now()).count(),
    })


@require_POST
def ask(request):
    data = json.loads(request.body)
    card = get_object_or_404(Card, id=data['card_id'])
    question = (data.get('question') or '').strip()[:1000]
    if not question:
        return HttpResponse('Ask something first.', status=400)

    def gen():
        try:
            yield from ai.stream_answer(card, question)
        except ai.AIError as e:
            yield f'\n\n[AI error: {e}]'

    return StreamingHttpResponse(gen(), content_type='text/plain; charset=utf-8')


@require_POST
def generate(request):
    data = json.loads(request.body)
    topic = (data.get('topic') or '').strip()[:2000]
    if not topic:
        return JsonResponse({'error': 'Give a topic or paste notes.'}, status=400)
    deck, _ = Deck.objects.get_or_create(name=data.get('deck') or 'My Notes')
    try:
        items = ai.generate_cards(topic, n=min(int(data.get('n', 8)), 15))
    except ai.AIError as e:
        return JsonResponse({'error': str(e)}, status=502)
    created = []
    for it in items:
        if not isinstance(it, dict) or not it.get('title'):
            continue
        kind = it.get('kind') if it.get('kind') in ('concept', 'quiz', 'bug') else 'concept'
        choices = it.get('choices') if isinstance(it.get('choices'), list) else []
        answer = it.get('answer') if isinstance(it.get('answer'), int) else None
        if kind != 'concept' and (not choices or answer is None or answer >= len(choices)):
            kind, choices, answer = 'concept', [], None
        created.append(Card.objects.create(
            deck=deck, kind=kind, title=str(it['title'])[:200],
            body=str(it.get('body', '')), code=str(it.get('code', '')),
            choices=[str(c) for c in choices], answer=answer,
            explanation=str(it.get('explanation', ''))))
    return JsonResponse({'created': len(created), 'cards': [c.to_dict() for c in created]})


def manifest(request):
    return JsonResponse({
        'name': 'Django Swipe', 'short_name': 'DjSwipe', 'start_url': '/',
        'display': 'standalone', 'background_color': '#0f1115', 'theme_color': '#0f1115',
        'icons': [{'src': '/static/feed/icon.svg', 'sizes': 'any',
                   'type': 'image/svg+xml', 'purpose': 'any'}],
    }, content_type='application/manifest+json')


def service_worker(request):
    js = ("self.addEventListener('install',e=>self.skipWaiting());"
          "self.addEventListener('activate',e=>self.clients.claim());"
          "self.addEventListener('fetch',()=>{});")
    return HttpResponse(js, content_type='application/javascript')
