from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from . import views
from .hash_views import mumble_hashes, download_certlog, export_hashes_json
from accounts.dossier_views import dossiers_list, dossier_modal, dossier_save, create_dossier, delete_dossier

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("anime/", include("anime.urls")),
    path("doujinshi/", include("doujinshi.urls")),
    path("recon/", include("recon.urls")),
    path("", login_required(views.home), name="home"),
    
    # Dossiers Management
    path("dossiers/", dossiers_list, name="dossiers_list"),
    path("dossiers/create/", create_dossier, name="create_dossier"),
    path("dossiers/<int:dossier_id>/", dossier_modal, name="dossier_modal"),
    path("dossiers/<int:dossier_id>/save/", dossier_save, name="dossier_save"),
    path("dossiers/<int:dossier_id>/delete/", delete_dossier, name="delete_dossier"),
    
    # Hash Management
    path("mumble-hashes/", mumble_hashes, name="mumble_hashes"),
    path("download-certlog/", download_certlog, name="download_certlog"),
    path("export-hashes-json/", export_hashes_json, name="export_hashes_json"),
    
    # Discord Relay Management
    path("relay/", include("relay.urls")),
    
    path("metrics/", include("django_prometheus.urls")),
    
    # Catch-all 404 handler (must be last)
    path("<path:path>", views.page_not_found, name="page_not_found"),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# 404 handler
handler404 = 'anime_site.views.page_not_found'
