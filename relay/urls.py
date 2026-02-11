from django.urls import path
from . import views

app_name = 'relay'

urlpatterns = [
    # Web views
    path('', views.relay_list, name='list'),
    path('<int:relay_id>/', views.relay_detail, name='detail'),
    path('<int:relay_id>/messages/', views.relay_messages, name='messages'),
    path('<int:relay_id>/logs/', views.relay_logs, name='logs'),
    
    # Management API
    path('create/', views.relay_create, name='create'),
    path('<int:relay_id>/update/', views.relay_update, name='update'),
    path('<int:relay_id>/start/', views.relay_start, name='start'),
    path('<int:relay_id>/stop/', views.relay_stop, name='stop'),
    path('<int:relay_id>/restart/', views.relay_restart, name='restart'),
    path('<int:relay_id>/delete/', views.relay_delete, name='delete'),
    
    # Channel mappings
    path('<int:relay_id>/mappings/add/', views.mapping_add, name='mapping_add'),
    path('mappings/<int:mapping_id>/delete/', views.mapping_delete, name='mapping_delete'),
    path('mappings/<int:mapping_id>/edit/', views.mapping_edit, name='mapping_edit'),
    
    # API for relay client (called by Docker containers)
    path('api/instances/<int:relay_id>/config/', views.api_get_config, name='api_config'),
    path('api/instances/<int:relay_id>/stats/', views.api_update_stats, name='api_stats'),
    path('api/instances/<int:relay_id>/logs/', views.api_add_log, name='api_logs'),
    path('api/instances/<int:relay_id>/mappings/sync/', views.api_sync_mapping, name='api_mapping_sync'),

    # UI helper API (browser only)
    path('api/instances/<int:relay_id>/guilds/', views.api_list_guilds, name='api_guilds'),
    path('api/instances/<int:relay_id>/channels/', views.api_list_channels, name='api_channels'),
    
    # Repeater webhook (receives webhook messages and forwards to destinations)
    path('webhook/repeat/', views.webhook_repeater, name='webhook_repeater'),
    
    # Repeater management UI
    path('repeater-manager/', views.repeater_manager, name='repeater_manager'),
    path('api/repeater/mappings/', views.api_get_repeater_mappings, name='api_repeater_mappings'),
    path('api/repeater/mappings/add/', views.api_add_repeater_mapping, name='api_add_repeater_mapping'),
    path('api/repeater/mappings/<int:mapping_id>/delete/', views.api_delete_repeater_mapping, name='api_delete_repeater_mapping'),
]
