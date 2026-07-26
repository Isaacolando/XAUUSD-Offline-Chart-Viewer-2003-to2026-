from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/candles", views.api_candles, name="api_candles"),
    path("api/pd_arrays", views.api_pd_arrays, name="api_pd_arrays"),
    path("api/bounds", views.api_bounds, name="api_bounds"),
]
