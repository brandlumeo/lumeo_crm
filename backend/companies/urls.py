from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CurrentCompanyView, InvoiceSettingsView, TestLetterpadView, UnitViewSet, PaymentMethodViewSet

app_name = "companies"

router = DefaultRouter()
router.register("units", UnitViewSet, basename="unit")
router.register("payment-methods", PaymentMethodViewSet, basename="payment-method")

urlpatterns = [
    path("current/", CurrentCompanyView.as_view(), name="current"),
    path("current/test-letterpad/", TestLetterpadView.as_view(), name="test-letterpad"),
    path("invoice-settings/", InvoiceSettingsView.as_view(), name="invoice-settings"),
    path("", include(router.urls)),
]
