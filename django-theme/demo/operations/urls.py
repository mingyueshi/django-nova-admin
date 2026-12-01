from django.urls import path
from . import cases, catalogue, integrations, prices, sites

app_name = "operations"
urlpatterns = [

    path("prices/", prices.prices, name="prices"),
    path("batches/<int:pk>/", prices.batch, name="batch"),
    path("plans/", prices.plans, name="plans"),
    path("plans/<int:pk>/", prices.plans, name="plan"),
    path("config/", sites.settings, name="settings"),
    path("config/<int:pk>/", sites.settings, name="setting"),
    path("orders/", cases.cases, name="cases"),
    path("orders/<int:pk>/", cases.cases, name="case"),
    path("applications/", integrations.applications, name="apps"),
    path("applications/<int:pk>/", integrations.applications, name="app"),
    path("sites/", sites.sites, name="sites"),
    path("sites/<int:pk>/", sites.sites, name="site"),
    path("reviews/", cases.reviews, name="reviews"),
    path("reviews/<int:pk>/", cases.reviews, name="review"),
    path("catalogue/", catalogue.catalogue, name="catalogue"),
]
