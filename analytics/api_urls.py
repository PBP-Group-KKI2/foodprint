from django.urls import path

from analytics import api_views

app_name = "analytics_api"

urlpatterns = [
    path("summary/", api_views.summary, name="summary"),
    path("presets/", api_views.preset_list, name="preset-list"),
    path("presets/<int:preset_id>/", api_views.preset_detail, name="preset-detail"),
]
