from django.contrib import admin

from .models import Card, Deck, Lesson, Review

admin.site.register(Deck)
admin.site.register(Review)
admin.site.register(Lesson)


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'deck')
    list_filter = ('deck', 'lesson', 'kind')
