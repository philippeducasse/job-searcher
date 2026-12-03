from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api

router = DefaultRouter()
router.register("jobs", api.JobViewSet, basename="job")
router.register("companies", api.CompanyViewSet, basename="company")

urlpatterns = [
    path("facets/", api.facets, name="facets"),
    path("scrape/", api.scrape, name="scrape"),
    path("scrape/latest/", api.scrape_latest, name="scrape-latest"),
    path("", include(router.urls)),
]
