from django.urls import path

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('api/cards/', views.cards, name='cards'),
    path('api/review/', views.review, name='review'),
    path('api/ask/', views.ask, name='ask'),
    path('api/generate/', views.generate, name='generate'),
    path('api/outline/', views.outline, name='outline'),
    path('api/stats/', views.stats, name='stats'),
    path('manifest.webmanifest', views.manifest, name='manifest'),
    path('sw.js', views.service_worker, name='sw'),
]
