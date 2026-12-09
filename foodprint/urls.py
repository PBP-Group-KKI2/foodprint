"""
URL configuration for pbp_foodprint project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('main.urls')),
    path('learn/', include('educational_hub.urls')),
    path('tasks/', include('task_dispatch.urls')),
    path('analytics/', include('analytics.urls')),
]
# REST API used by the FoodPrint mobile app.
urlpatterns += [
    path('api/v1/', include('main.api_urls')),
    path('api/v1/rewards/', include('rewards.api_urls')),
    path('api/v1/learn/', include('educational_hub.api_urls')),
    path('api/v1/analytics/', include('analytics.api_urls')),
    path('api/v1/tasks/', include('task_dispatch.api_urls')),
    path('api-auth/', include('rest_framework.urls')),
    # API documentation, generated from the code.
    path('api/schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='api-schema'), name='api-docs'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='api-schema'), name='api-redoc'),
]
