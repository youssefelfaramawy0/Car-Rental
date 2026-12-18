import json
from collections import defaultdict
from datetime import datetime, time
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.shortcuts import render
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import User
from .models import Car, CarCategory, Office, Payment, Rental, Reservation


def _parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _get_common_filters(request):
    start_date_str = request.GET.get("start_date", "").strip()
    end_date_str = request.GET.get("end_date", "").strip()
    office_id = request.GET.get("office", "").strip()
    category_id = request.GET.get("category", "").strip()
    status = request.GET.get("status", "").strip()
    payment_method = request.GET.get("payment_method", "").strip()

    return {
        "start_date_str": start_date_str,
        "end_date_str": end_date_str,
        "start_date": _parse_date(start_date_str),
        "end_date": _parse_date(end_date_str),
        "office_id": office_id,
        "category_id": category_id,
        "status": status,
        "payment_method": payment_method,
        "offices": Office.objects.all().order_by("office_name"),
        "categories": CarCategory.objects.all().order_by("category_name"),
    }


def _filter_reservations(qs, filters):
    if filters["start_date"]:
        qs = qs.filter(reservation_date__date__gte=filters["start_date"])
    if filters["end_date"]:
        qs = qs.filter(reservation_date__date__lte=filters["end_date"])
    if filters["office_id"]:
        qs = qs.filter(pickup_office_id=filters["office_id"])
    if filters["category_id"]:
        qs = qs.filter(car__category_id=filters["category_id"])
    if filters["status"]:
        qs = qs.filter(status=filters["status"])
    return qs


def _filter_payments(qs, filters):
    if filters["start_date"]:
        qs = qs.filter(payment_date__date__gte=filters["start_date"])
    if filters["end_date"]:
        qs = qs.filter(payment_date__date__lte=filters["end_date"])
    if filters["office_id"]:
        qs = qs.filter(reservation__pickup_office_id=filters["office_id"])
    if filters["category_id"]:
        qs = qs.filter(reservation__car__category_id=filters["category_id"])
    if filters["payment_method"]:
        qs = qs.filter(payment_method=filters["payment_method"])
    return qs


def get_admin_dashboard_context(request):
    filters = _get_common_filters(request)

    res_qs = _filter_reservations(
        Reservation.objects.select_related(
            "customer", "car", "car__category", "pickup_office", "return_office"
        ),
        filters,
    )
    pay_qs = _filter_payments(
        Payment.objects.select_related(
            "reservation", "reservation__customer", "reservation__car", "reservation__pickup_office"
        ),
        filters,
    )

    total_customers = User.objects.filter(role="Customer").count()
    total_employees = User.objects.filter(role="Employee").count()
    total_cars = Car.objects.count()
    total_offices = Office.objects.count()

    in_progress_car_ids = set(
        Reservation.objects.filter(
            status="In Progress", rental__actual_return_date__isnull=True
        ).values_list("car_id", flat=True)
    )
    available_cars = Car.objects.filter(status="Active").exclude(car_id__in=in_progress_car_ids).count()
    unavailable_cars = max(total_cars - available_cars, 0)

    total_reservations = res_qs.count()
    status_counts = {
        "Pending": res_qs.filter(status="Pending").count(),
        "Confirmed": res_qs.filter(status="Confirmed").count(),
        "In Progress": res_qs.filter(status="In Progress").count(),
        "Completed": res_qs.filter(status="Completed").count(),
        "Cancelled": res_qs.filter(status="Cancelled").count(),
    }

    completed_payments_qs = pay_qs.filter(payment_status="Completed")
    completed_payments_count = completed_payments_qs.count()
    total_revenue = completed_payments_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    # Outstanding payments across non-cancelled reservations
    non_cancelled_res = res_qs.exclude(status="Cancelled")
    outstanding_payments = Decimal("0.00")
    paid_by_res = defaultdict(Decimal)
    for p in Payment.objects.filter(
        reservation__in=non_cancelled_res, payment_status="Completed"
    ).values("reservation_id").annotate(paid=Sum("amount")):
        paid_by_res[p["reservation_id"]] = p["paid"] or Decimal("0.00")

    add_charges_by_res = defaultdict(Decimal)
    for r in Rental.objects.filter(reservation__in=non_cancelled_res).values(
        "reservation_id", "additional_charges"
    ):
        add_charges_by_res[r["reservation_id"]] = r["additional_charges"] or Decimal("0.00")

    for r in non_cancelled_res:
        due = (r.total_cost or Decimal("0.00")) + add_charges_by_res[r.reservation_id]
        rem = due - paid_by_res[r.reservation_id]
        if rem > 0:
            outstanding_payments += rem

    # Monthly Revenue & Monthly Reservations Trends
    monthly_rev_map = defaultdict(Decimal)
    for p in completed_payments_qs.order_by("payment_date"):
        key = p.payment_date.strftime("%Y-%m")
        monthly_rev_map[key] += p.amount or Decimal("0.00")

    monthly_res_map = defaultdict(int)
    for r in res_qs.order_by("reservation_date"):
        key = r.reservation_date.strftime("%Y-%m")
        monthly_res_map[key] += 1

    all_months = sorted(set(monthly_rev_map.keys()) | set(monthly_res_map.keys()))
    month_labels = [datetime.strptime(m, "%Y-%m").strftime("%b %Y") for m in all_months]
    monthly_revenue_data = [float(monthly_rev_map[m]) for m in all_months]
    monthly_reservations_data = [monthly_res_map[m] for m in all_months]

    # Revenue by Office
    office_rev_rows = (
        completed_payments_qs.values("reservation__pickup_office__office_name")
        .annotate(revenue=Sum("amount"))
        .order_by("-revenue")
    )
    office_labels = [r["reservation__pickup_office__office_name"] or "Unknown" for r in office_rev_rows]
    office_revenue_data = [float(r["revenue"] or 0) for r in office_rev_rows]

    # Cars by Category
    cat_rows = Car.objects.values("category__category_name").annotate(cnt=Count("car_id")).order_by("-cnt")
    category_labels = [r["category__category_name"] or "Uncategorized" for r in cat_rows]
    category_counts = [r["cnt"] for r in cat_rows]

    # Payment Methods Distribution
    method_rows = (
        completed_payments_qs.values("payment_method")
        .annotate(total=Sum("amount"), cnt=Count("payment_id"))
        .order_by("-total")
    )
    method_labels = [r["payment_method"] for r in method_rows]
    method_totals = [float(r["total"] or 0) for r in method_rows]

    # Additional Tables
    recent_reservations = res_qs.order_by("-reservation_date")[:6]
    recent_payments = pay_qs.order_by("-payment_date")[:6]
    recent_customers = User.objects.filter(role="Customer").order_by("-user_id")[:6]

    top_cars = (
        Car.objects.select_related("category", "office")
        .annotate(
            res_count=Count("reservation", filter=Q(reservation__in=res_qs)),
            revenue=Sum(
                "reservation__payments__amount",
                filter=Q(
                    reservation__in=res_qs,
                    reservation__payments__payment_status="Completed",
                ),
            ),
        )
        .order_by("-res_count", "-revenue")[:5]
    )

    office_performance = (
        Office.objects.annotate(
            car_count=Count("car", distinct=True),
            res_count=Count("pickup_reservations", filter=Q(pickup_reservations__in=res_qs), distinct=True),
            revenue=Sum(
                "pickup_reservations__payments__amount",
                filter=Q(
                    pickup_reservations__in=res_qs,
                    pickup_reservations__payments__payment_status="Completed",
                ),
            ),
        )
        .order_by("-revenue", "-res_count")
    )

    charts_json = json.dumps(
        {
            "monthLabels": month_labels,
            "monthlyRevenue": monthly_revenue_data,
            "monthlyReservations": monthly_reservations_data,
            "officeLabels": office_labels,
            "officeRevenue": office_revenue_data,
            "categoryLabels": category_labels,
            "categoryCounts": category_counts,
            "statusLabels": list(status_counts.keys()),
            "statusCounts": list(status_counts.values()),
            "methodLabels": method_labels,
            "methodTotals": method_totals,
        }
    )

    return {
        "filters": filters,
        "total_customers": total_customers,
        "total_employees": total_employees,
        "total_cars": total_cars,
        "available_cars": available_cars,
        "unavailable_cars": unavailable_cars,
        "total_offices": total_offices,
        "total_reservations": total_reservations,
        "active_rentals_count": status_counts["In Progress"],
        "completed_rentals_count": status_counts["Completed"],
        "pending_reservations_count": status_counts["Pending"],
        "cancelled_reservations_count": status_counts["Cancelled"],
        "reservation_status_counts": status_counts,
        "total_revenue": total_revenue,
        "completed_payments_count": completed_payments_count,
        "outstanding_payments": outstanding_payments,
        "recent_reservations": recent_reservations,
        "recent_payments": recent_payments,
        "top_cars": top_cars,
        "office_performance": office_performance,
        "recent_customers": recent_customers,
        "charts_json": charts_json,
    }


@role_required(["Admin"])
def financial_analytics(request):
    filters = _get_common_filters(request)
    pay_qs = _filter_payments(
        Payment.objects.select_related(
            "reservation", "reservation__customer", "reservation__car", "reservation__pickup_office"
        ),
        filters,
    )
    completed_qs = pay_qs.filter(payment_status="Completed")
    pending_qs = pay_qs.filter(payment_status="Pending")

    total_received = completed_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    pending_amount = pending_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    completed_count = completed_qs.count()
    avg_payment = (total_received / completed_count) if completed_count else Decimal("0.00")

    # Outstanding from reservations
    res_qs = _filter_reservations(Reservation.objects.exclude(status="Cancelled"), filters)
    paid_by_res = defaultdict(Decimal)
    for p in Payment.objects.filter(reservation__in=res_qs, payment_status="Completed").values(
        "reservation_id"
    ).annotate(paid=Sum("amount")):
        paid_by_res[p["reservation_id"]] = p["paid"] or Decimal("0.00")
    add_by_res = defaultdict(Decimal)
    for r in Rental.objects.filter(reservation__in=res_qs).values("reservation_id", "additional_charges"):
        add_by_res[r["reservation_id"]] = r["additional_charges"] or Decimal("0.00")
    total_outstanding = Decimal("0.00")
    for r in res_qs:
        rem = (r.total_cost or Decimal("0.00")) + add_by_res[r.reservation_id] - paid_by_res[r.reservation_id]
        if rem > 0:
            total_outstanding += rem

    daily_map = defaultdict(Decimal)
    monthly_map = defaultdict(Decimal)
    yearly_map = defaultdict(Decimal)
    for p in completed_qs.order_by("payment_date"):
        daily_map[p.payment_date.strftime("%Y-%m-%d")] += p.amount or Decimal("0.00")
        monthly_map[p.payment_date.strftime("%Y-%m")] += p.amount or Decimal("0.00")
        yearly_map[p.payment_date.strftime("%Y")] += p.amount or Decimal("0.00")

    sorted_days = sorted(daily_map.keys())[-30:]
    sorted_months = sorted(monthly_map.keys())
    sorted_years = sorted(yearly_map.keys())

    rev_by_office = (
        completed_qs.values("reservation__pickup_office__office_name")
        .annotate(total=Sum("amount"), cnt=Count("payment_id"))
        .order_by("-total")
    )
    rev_by_method = (
        completed_qs.values("payment_method")
        .annotate(total=Sum("amount"), cnt=Count("payment_id"))
        .order_by("-total")
    )

    charts_json = json.dumps(
        {
            "dailyLabels": sorted_days,
            "dailyRevenue": [float(daily_map[d]) for d in sorted_days],
            "monthlyLabels": [datetime.strptime(m, "%Y-%m").strftime("%b %Y") for m in sorted_months],
            "monthlyRevenue": [float(monthly_map[m]) for m in sorted_months],
            "yearlyLabels": sorted_years,
            "yearlyRevenue": [float(yearly_map[y]) for y in sorted_years],
            "officeLabels": [r["reservation__pickup_office__office_name"] or "Unknown" for r in rev_by_office],
            "officeRevenue": [float(r["total"] or 0) for r in rev_by_office],
            "methodLabels": [r["payment_method"] for r in rev_by_method],
            "methodRevenue": [float(r["total"] or 0) for r in rev_by_method],
            "paidVsOutstanding": [float(total_received), float(total_outstanding)],
        }
    )

    return render(
        request,
        "rental/analytics_financial.html",
        {
            "filters": filters,
            "total_received": total_received,
            "pending_amount": pending_amount,
            "total_outstanding": total_outstanding,
            "completed_count": completed_count,
            "avg_payment": avg_payment,
            "rev_by_office": rev_by_office,
            "rev_by_method": rev_by_method,
            "yearly_rows": [(y, yearly_map[y]) for y in reversed(sorted_years)],
            "recent_payments": pay_qs.order_by("-payment_date")[:15],
            "charts_json": charts_json,
        },
    )


@role_required(["Admin"])
def reservation_analytics(request):
    filters = _get_common_filters(request)
    res_qs = _filter_reservations(
        Reservation.objects.select_related("customer", "car", "car__category", "pickup_office"),
        filters,
    )

    total_res = res_qs.count()
    cancelled_count = res_qs.filter(status="Cancelled").count()
    cancellation_rate = round((cancelled_count / total_res) * 100, 1) if total_res else 0.0
    total_val = res_qs.aggregate(total=Sum("total_cost"))["total"] or Decimal("0.00")
    avg_res_value = (total_val / total_res) if total_res else Decimal("0.00")

    monthly_map = defaultdict(int)
    for r in res_qs.order_by("reservation_date"):
        monthly_map[r.reservation_date.strftime("%Y-%m")] += 1
    sorted_months = sorted(monthly_map.keys())

    by_status = res_qs.values("status").annotate(cnt=Count("reservation_id")).order_by("-cnt")
    by_office = (
        res_qs.values("pickup_office__office_name")
        .annotate(cnt=Count("reservation_id"), val=Sum("total_cost"))
        .order_by("-cnt")
    )
    by_category = (
        res_qs.values("car__category__category_name")
        .annotate(cnt=Count("reservation_id"), val=Sum("total_cost"))
        .order_by("-cnt")
    )
    most_reserved_cars = (
        res_qs.values("car__car_id", "car__brand", "car__model", "car__plate_number")
        .annotate(cnt=Count("reservation_id"), val=Sum("total_cost"))
        .order_by("-cnt")[:10]
    )

    charts_json = json.dumps(
        {
            "monthLabels": [datetime.strptime(m, "%Y-%m").strftime("%b %Y") for m in sorted_months],
            "monthCounts": [monthly_map[m] for m in sorted_months],
            "statusLabels": [r["status"] for r in by_status],
            "statusCounts": [r["cnt"] for r in by_status],
            "officeLabels": [r["pickup_office__office_name"] or "Unknown" for r in by_office],
            "officeCounts": [r["cnt"] for r in by_office],
            "categoryLabels": [r["car__category__category_name"] or "Uncategorized" for r in by_category],
            "categoryCounts": [r["cnt"] for r in by_category],
        }
    )

    return render(
        request,
        "rental/analytics_reservations.html",
        {
            "filters": filters,
            "total_res": total_res,
            "cancelled_count": cancelled_count,
            "cancellation_rate": cancellation_rate,
            "avg_res_value": avg_res_value,
            "by_status": by_status,
            "by_office": by_office,
            "by_category": by_category,
            "most_reserved_cars": most_reserved_cars,
            "charts_json": charts_json,
        },
    )


@role_required(["Admin"])
def fleet_analytics(request):
    filters = _get_common_filters(request)
    car_qs = Car.objects.select_related("category", "office")
    if filters["office_id"]:
        car_qs = car_qs.filter(office_id=filters["office_id"])
    if filters["category_id"]:
        car_qs = car_qs.filter(category_id=filters["category_id"])

    total_fleet = car_qs.count()
    maintenance_count = car_qs.filter(status="Maintenance").count()
    out_of_service_count = car_qs.filter(status="Out Of Service").count()
    in_progress_ids = set(
        Reservation.objects.filter(
            status="In Progress", rental__actual_return_date__isnull=True
        ).values_list("car_id", flat=True)
    )
    available_count = car_qs.filter(status="Active").exclude(car_id__in=in_progress_ids).count()
    unavailable_count = max(total_fleet - available_count, 0)
    utilization_rate = round((len(in_progress_ids) / total_fleet) * 100, 1) if total_fleet else 0.0

    by_category = car_qs.values("category__category_name").annotate(cnt=Count("car_id")).order_by("-cnt")
    by_office = car_qs.values("office__office_name").annotate(cnt=Count("car_id")).order_by("-cnt")

    res_filter = Q()
    if filters["start_date"]:
        res_filter &= Q(reservation__reservation_date__date__gte=filters["start_date"])
    if filters["end_date"]:
        res_filter &= Q(reservation__reservation_date__date__lte=filters["end_date"])

    car_performance = list(
        car_qs.annotate(
            rental_count=Count("reservation", filter=res_filter & ~Q(reservation__status="Cancelled"), distinct=True),
            revenue=Sum(
                "reservation__payments__amount",
                filter=res_filter & Q(reservation__payments__payment_status="Completed"),
            ),
        ).order_by("-rental_count", "-revenue")
    )
    for c in car_performance:
        c.revenue = c.revenue or Decimal("0.00")

    most_rented = car_performance[:5]
    least_rented = list(reversed(car_performance[-5:])) if car_performance else []

    charts_json = json.dumps(
        {
            "availLabels": ["Available", "Unavailable"],
            "availCounts": [available_count, unavailable_count],
            "categoryLabels": [r["category__category_name"] or "Uncategorized" for r in by_category],
            "categoryCounts": [r["cnt"] for r in by_category],
            "officeLabels": [r["office__office_name"] or "Unknown" for r in by_office],
            "officeCounts": [r["cnt"] for r in by_office],
            "topCarLabels": [f"{c.brand} {c.model}" for c in car_performance[:8]],
            "topCarRevenue": [float(c.revenue) for c in car_performance[:8]],
        }
    )

    return render(
        request,
        "rental/analytics_fleet.html",
        {
            "filters": filters,
            "total_fleet": total_fleet,
            "available_count": available_count,
            "unavailable_count": unavailable_count,
            "maintenance_count": maintenance_count,
            "out_of_service_count": out_of_service_count,
            "utilization_rate": utilization_rate,
            "most_rented": most_rented,
            "least_rented": least_rented,
            "car_performance": car_performance,
            "charts_json": charts_json,
        },
    )


@role_required(["Admin"])
def customer_analytics(request):
    filters = _get_common_filters(request)
    customers = list(User.objects.filter(role="Customer"))
    total_customers = len(customers)

    res_qs = _filter_reservations(Reservation.objects.all(), filters)
    total_res = res_qs.count()
    avg_res_per_customer = round(total_res / total_customers, 2) if total_customers else 0.0

    # First reservation month per customer (real activity over time)
    first_res_map = {}
    for r in Reservation.objects.order_by("reservation_date").values("customer_id", "reservation_date"):
        cid = r["customer_id"]
        if cid not in first_res_map:
            first_res_map[cid] = r["reservation_date"].strftime("%Y-%m")
    new_cust_by_month = defaultdict(int)
    for m in first_res_map.values():
        new_cust_by_month[m] += 1
    sorted_months = sorted(new_cust_by_month.keys())

    cust_stats = list(
        User.objects.filter(role="Customer")
        .annotate(
            res_count=Count("reservations", filter=Q(reservations__in=res_qs), distinct=True),
            total_spent=Sum(
                "reservations__payments__amount",
                filter=Q(
                    reservations__in=res_qs,
                    reservations__payments__payment_status="Completed",
                ),
            ),
        )
        .order_by("-total_spent", "-res_count")
    )
    for c in cust_stats:
        c.total_spent = c.total_spent or Decimal("0.00")

    repeat_customers = sum(1 for c in cust_stats if c.res_count >= 2)
    single_customers = sum(1 for c in cust_stats if c.res_count == 1)
    no_res_customers = sum(1 for c in cust_stats if c.res_count == 0)

    top_by_res = sorted(cust_stats, key=lambda c: c.res_count, reverse=True)[:10]
    top_by_spend = cust_stats[:10]

    charts_json = json.dumps(
        {
            "monthLabels": [datetime.strptime(m, "%Y-%m").strftime("%b %Y") for m in sorted_months],
            "newCustomerCounts": [new_cust_by_month[m] for m in sorted_months],
            "segmentLabels": ["Repeat (2+ bookings)", "Single Booking", "No Bookings Yet"],
            "segmentCounts": [repeat_customers, single_customers, no_res_customers],
            "topSpendLabels": [c.full_name for c in top_by_spend[:6]],
            "topSpendValues": [float(c.total_spent) for c in top_by_spend[:6]],
        }
    )

    return render(
        request,
        "rental/analytics_customers.html",
        {
            "filters": filters,
            "total_customers": total_customers,
            "repeat_customers": repeat_customers,
            "single_customers": single_customers,
            "avg_res_per_customer": avg_res_per_customer,
            "top_by_res": top_by_res,
            "top_by_spend": top_by_spend,
            "charts_json": charts_json,
        },
    )


@role_required(["Admin"])
def office_analytics(request):
    filters = _get_common_filters(request)
    res_qs = _filter_reservations(Reservation.objects.all(), filters)

    offices = list(
        Office.objects.annotate(
            car_count=Count("car", distinct=True),
            res_count=Count("pickup_reservations", filter=Q(pickup_reservations__in=res_qs), distinct=True),
            return_count=Count("return_reservations", filter=Q(return_reservations__in=res_qs), distinct=True),
            revenue=Sum(
                "pickup_reservations__payments__amount",
                filter=Q(
                    pickup_reservations__in=res_qs,
                    pickup_reservations__payments__payment_status="Completed",
                ),
            ),
        ).order_by("-res_count", "-revenue")
    )
    for o in offices:
        o.revenue = o.revenue or Decimal("0.00")

    most_active_office = offices[0] if offices else None

    charts_json = json.dumps(
        {
            "officeLabels": [o.office_name for o in offices],
            "officeReservations": [o.res_count for o in offices],
            "officeRevenue": [float(o.revenue) for o in offices],
            "officeCars": [o.car_count for o in offices],
        }
    )

    return render(
        request,
        "rental/analytics_offices.html",
        {
            "filters": filters,
            "offices_stats": offices,
            "most_active_office": most_active_office,
            "total_offices": len(offices),
            "charts_json": charts_json,
        },
    )


@role_required(["Admin"])
def admin_reports(request):
    """
    Supports the 4 required reports:
    1. Reservations within a selected period (with car & customer info).
    2. Car status on a specific date.
    3. Reservations belonging to a selected customer (with model & plate number).
    4. Daily payments within a selected period.
    """

    today = timezone.localdate()
    report_type = request.GET.get("report", "reservations_period").strip()

    start_date_str = request.GET.get("start_date", today.replace(day=1).strftime("%Y-%m-%d")).strip()
    end_date_str = request.GET.get("end_date", today.strftime("%Y-%m-%d")).strip()
    target_date_str = request.GET.get("target_date", today.strftime("%Y-%m-%d")).strip()
    customer_id = request.GET.get("customer_id", "").strip()

    start_date = _parse_date(start_date_str)
    end_date = _parse_date(end_date_str)
    target_date = _parse_date(target_date_str)

    customers = User.objects.filter(role="Customer").order_by("full_name")

    period_reservations = []
    car_status_rows = []
    customer_reservations = []
    selected_customer = None
    daily_payments_summary = []
    period_payments = []
    period_payments_total = Decimal("0.00")

    if report_type == "reservations_period" and start_date and end_date:
        period_reservations = (
            Reservation.objects.filter(
                reservation_date__date__gte=start_date,
                reservation_date__date__lte=end_date,
            )
            .select_related("customer", "car", "pickup_office", "return_office")
            .order_by("-reservation_date")
        )

    elif report_type == "car_status_date" and target_date:
        day_start = timezone.make_aware(datetime.combine(target_date, time.min))
        day_end = timezone.make_aware(datetime.combine(target_date, time.max))

        cars = Car.objects.select_related("category", "office").order_by("brand", "model")
        for car in cars:
            if car.status != "Active":
                date_status = car.status
                active_res = None
            else:
                active_res = (
                    Reservation.objects.filter(car=car)
                    .filter(
                        Q(
                            status__in=["Pending", "Confirmed"],
                            pickup_date__lte=day_end,
                            return_date__gte=day_start,
                        )
                        | Q(
                            status="Completed",
                            rental__actual_pickup_date__lte=day_end,
                            rental__actual_return_date__gte=day_start,
                        )
                        | Q(
                            status="In Progress",
                            pickup_date__lte=day_end,
                            rental__actual_return_date__isnull=True,
                        )
                        | Q(
                            status="In Progress",
                            pickup_date__lte=day_end,
                            rental__actual_return_date__gte=day_start,
                        )
                    )
                    .select_related("customer")
                    .first()
                )
                if not active_res:
                    date_status = "Available"
                elif active_res.status in ("In Progress", "Completed"):
                    date_status = "Rented"
                else:
                    date_status = f"Reserved ({active_res.status})"

            car_status_rows.append(
                {
                    "car": car,
                    "date_status": date_status,
                    "reservation": active_res,
                }
            )

    elif report_type == "customer_reservations" and customer_id:
        selected_customer = User.objects.filter(user_id=customer_id, role="Customer").first()
        if selected_customer:
            customer_reservations = (
                Reservation.objects.filter(customer=selected_customer)
                .select_related("car", "car__category", "pickup_office", "return_office")
                .order_by("-reservation_date")
            )

    elif report_type == "daily_payments" and start_date and end_date:
        period_payments = list(
            Payment.objects.filter(
                payment_date__date__gte=start_date,
                payment_date__date__lte=end_date,
            )
            .select_related("reservation", "reservation__customer", "reservation__car")
            .order_by("-payment_date")
        )
        daily_totals = defaultdict(lambda: {"count": 0, "completed_total": Decimal("0.00"), "all_total": Decimal("0.00")})
        for p in period_payments:
            dkey = p.payment_date.strftime("%Y-%m-%d")
            daily_totals[dkey]["count"] += 1
            daily_totals[dkey]["all_total"] += p.amount or Decimal("0.00")
            if p.payment_status == "Completed":
                daily_totals[dkey]["completed_total"] += p.amount or Decimal("0.00")
                period_payments_total += p.amount or Decimal("0.00")

        daily_payments_summary = [
            {"date": d, **daily_totals[d]} for d in sorted(daily_totals.keys(), reverse=True)
        ]

    return render(
        request,
        "rental/admin_reports.html",
        {
            "report_type": report_type,
            "start_date_str": start_date_str,
            "end_date_str": end_date_str,
            "target_date_str": target_date_str,
            "customer_id": customer_id,
            "customers": customers,
            "selected_customer": selected_customer,
            "period_reservations": period_reservations,
            "car_status_rows": car_status_rows,
            "customer_reservations": customer_reservations,
            "daily_payments_summary": daily_payments_summary,
            "period_payments": period_payments,
            "period_payments_total": period_payments_total,
        },
    )
