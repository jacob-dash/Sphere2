from django.urls import path

from . import views

urlpatterns = [
    path("calendar/", views.calendar, name="anime_calendar"),
    path("lists/", views.anilist_lists, name="anilist_lists"),
    path("anilist/connect/", views.anilist_connect, name="anilist_connect"),
    path("anilist/callback/", views.anilist_callback, name="anilist_callback"),
    path("anilist/disconnect/", views.anilist_disconnect, name="anilist_disconnect"),
    path("anilist/progress/", views.update_anilist_progress, name="anilist_progress"),
]
