from datetime import timedelta

from django.db import models
from django.utils import timezone


class Deck(models.Model):
    name = models.CharField(max_length=100, unique=True)
    hidden = models.BooleanField(default=False)  # hidden decks never appear in the feed

    def __str__(self):
        return self.name


class Lesson(models.Model):
    order = models.PositiveSmallIntegerField(unique=True)
    title = models.CharField(max_length=100)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f'{self.order}. {self.title}'


class Card(models.Model):
    CONCEPT, QUIZ, BUG = 'concept', 'quiz', 'bug'
    KINDS = [(CONCEPT, 'Concept'), (QUIZ, 'Quiz'), (BUG, 'Spot the bug')]

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name='cards')
    lesson = models.ForeignKey(Lesson, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name='cards')  # set => part of the guided path
    position = models.PositiveSmallIntegerField(default=0)  # order inside a lesson
    kind = models.CharField(max_length=10, choices=KINDS, default=CONCEPT)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    code = models.TextField(blank=True)
    choices = models.JSONField(default=list, blank=True)  # quiz/bug: list of strings
    answer = models.PositiveSmallIntegerField(null=True, blank=True)  # index into choices
    explanation = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'[{self.kind}] {self.title}'

    def to_dict(self):
        return {
            'id': self.id, 'kind': self.kind, 'deck': self.deck.name,
            'title': self.title, 'body': self.body, 'code': self.code,
            'choices': self.choices, 'answer': self.answer,
            'explanation': self.explanation,
        }


class Review(models.Model):
    """Leitner-box spaced repetition: right -> next box (longer wait), wrong -> box 0."""
    INTERVALS = [timedelta(minutes=5), timedelta(days=1), timedelta(days=3),
                 timedelta(days=7), timedelta(days=21)]

    card = models.OneToOneField(Card, on_delete=models.CASCADE, related_name='review')
    box = models.PositiveSmallIntegerField(default=0)
    due = models.DateTimeField(default=timezone.now)
    seen = models.PositiveIntegerField(default=0)
    correct = models.PositiveIntegerField(default=0)

    def record(self, was_correct):
        self.seen += 1
        if was_correct:
            self.correct += 1
            self.box = min(self.box + 1, len(self.INTERVALS) - 1)
        else:
            self.box = 0
        self.due = timezone.now() + self.INTERVALS[self.box]
        self.save()
