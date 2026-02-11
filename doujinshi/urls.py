from django.urls import path
from . import views

app_name = 'doujinshi'

urlpatterns = [
    path('', views.gallery, name='gallery'),
    path('view/<int:doujinshi_id>/', views.viewer, name='viewer'),
    path('page/<int:doujinshi_id>/<int:page_num>/', views.serve_local_page, name='serve_local_page'),
    path('bookmark/<int:doujinshi_id>/', views.toggle_bookmark, name='toggle_bookmark'),
    path('progress/<int:doujinshi_id>/', views.update_progress, name='update_progress'),
]
