from django.urls import path
from . import views, api

app_name = 'recon'

urlpatterns = [
    # Pages
    path('', views.recon_dashboard, name='dashboard'),
    path('owner/', views.owner_history, name='owner_history'),
    
    # API endpoints
    path('api/config/', views.api_config, name='api_config'),
    path('api/update-message-id/', views.api_update_message_id, name='api_update_message_id'),
    path('api/system/<int:system_id>/', views.api_system_data, name='api_system_data'),
    path('api/system-by-name/', views.api_system_by_name, name='api_system_by_name'),
    path('api/owner-ships/', views.api_owner_ships, name='api_owner_ships'),
    path('api/search/', views.api_search_ships, name='api_search'),
    path('api/ingest/', api.ingest_entity_log, name='api_ingest'),
    path('api/ingest-local/', api.ingest_local_log, name='api_ingest_local'),
]