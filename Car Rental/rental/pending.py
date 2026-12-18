from django.shortcuts import render

from accounts.decorators import role_required

from .models import Payment, Reservation


def pending_queryset():
    return Reservation.objects.filter(status="Pending").select_related(
        "customer", "car", "pickup_office", "return_office"
    ).order_by("reservation_date")


def pending_context(request):
    user = request.user
    if not (user.is_authenticated and user.role in ("Admin", "Employee")):
        return {}
    qs = pending_queryset()
    return {"pending_count": qs.count(), "pending_top": qs[:5]}


@role_required(["Admin", "Employee"])
def pending_requests(request):
    payments = Payment.objects.filter(payment_status="Pending").select_related(
        "reservation__customer"
    )
    return render(request, "rental/pending_requests.html", {
        "pending_all": pending_queryset(), "pending_payments": payments,
    })
