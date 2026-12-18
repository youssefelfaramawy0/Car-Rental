# ============================================================
# 1. IMPORTS
# ============================================================

import re

from datetime import datetime
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import Prefetch, Q
from django.utils import timezone

from .models import (
    Car,
    CarCategory,
    Office,
    Reservation,
    Payment,
    Rental,
)

from accounts.models import User
from accounts.decorators import role_required
from django.views.decorators.http import require_POST, require_http_methods

# ============================================================
# 2. CONSTANTS & HELPER FUNCTIONS
# ============================================================

CAR_STATUSES = [
    "Active",
    "Out Of Service",
    "Maintenance",
]

RESERVATION_BLOCKING_STATUSES = [
    "Pending",
    "Confirmed",
]

CUSTOMER_PAYMENT_METHOD = "Online"
STAFF_PAYMENT_METHODS = ["Cash", "Card"]


def staff_redirect(request):
    """
    Redirect Admin and Employee users to their appropriate page.
    """

    if request.user.role == "Admin":
        return redirect("manage_reservations")

    return redirect("employee_rentals")


def reservation_details_redirect(request, reservation_id):
    """
    Redirect users according to their role.
    """

    if request.user.role == "Customer":
        return redirect("reservation_details", reservation_id=reservation_id)

    reservation = Reservation.objects.filter(
        reservation_id=reservation_id, customer=request.user
    ).first()
    if request.user.role == "Admin" and reservation and request.POST.get("payment_method") == CUSTOMER_PAYMENT_METHOD:
        return redirect("reservation_details", reservation_id=reservation_id)

    return redirect("staff_reservation_details", reservation_id=reservation_id)


def get_completed_payments_total(reservation):
    """
    Calculate the total successfully paid amount.
    """

    payments = Payment.objects.filter(
        reservation=reservation, payment_status="Completed"
    )

    return sum((payment.amount for payment in payments), Decimal("0.00"))


def get_reservation_additional_charges(reservation):
    """
    Return additional charges recorded during car return.
    """

    rental = Rental.objects.filter(reservation=reservation).first()

    if rental:
        return rental.additional_charges or Decimal("0.00")

    return Decimal("0.00")


def get_reservation_financial_summary(reservation):
    """
    Calculate total due, paid amount and remaining amount.
    """

    additional_charges = get_reservation_additional_charges(reservation)

    total_due = reservation.total_cost + additional_charges

    total_paid = get_completed_payments_total(reservation)

    remaining_amount = max(total_due - total_paid, Decimal("0.00"))

    return {
        "additional_charges": additional_charges,
        "total_due": total_due,
        "total_paid": total_paid,
        "remaining_amount": remaining_amount,
    }


def has_reservation_conflict(
    car, pickup_date, return_date, exclude_reservation_id=None
):
    """
    Check whether a car has another conflicting reservation.

    Pending and Confirmed reservations block overlapping periods.

    In Progress reservations block availability until the actual
    return date.

    Cancelled and Completed reservations do not block availability.
    """

    conflicting_reservations = Reservation.objects.filter(car=car)

    if exclude_reservation_id is not None:
        conflicting_reservations = conflicting_reservations.exclude(
            reservation_id=exclude_reservation_id
        )

    conflicts = conflicting_reservations.filter(
        (
            Q(
                status__in=RESERVATION_BLOCKING_STATUSES,
                pickup_date__lt=return_date,
                return_date__gt=pickup_date,
            )
        )
        | (Q(status="In Progress", rental__actual_return_date__isnull=True))
        | (
            Q(
                status="In Progress",
                pickup_date__lt=return_date,
                rental__actual_return_date__gt=pickup_date,
            )
        )
    )

    return conflicts.exists()


# ============================================================
# 3. CAR MANAGEMENT - ADMIN
# ============================================================


@role_required(["Admin"])
def manage_cars(request):
    """
    Display all cars with their categories and current offices.
    """

    cars = Car.objects.select_related("category", "office").all().order_by("car_id")

    return render(request, "rental/manage_cars.html", {"cars": cars})


@role_required(["Admin"])
def add_car(request):
    """
    Add a new car.
    New cars are automatically assigned Active status.
    """

    categories = CarCategory.objects.all()
    offices = Office.objects.all()

    if request.method == "POST":

        brand = request.POST.get("brand", "").strip()
        model = request.POST.get("model", "").strip()
        year_input = request.POST.get("year", "").strip()
        color = request.POST.get("color", "").strip()

        plate_number = request.POST.get("plate_number", "").strip().upper()

        daily_rate_input = request.POST.get("daily_rate", "").strip()

        category_id = request.POST.get("category_id")
        office_id = request.POST.get("office_id")

        if not all(
            [
                brand,
                model,
                year_input,
                color,
                plate_number,
                daily_rate_input,
                category_id,
                office_id,
            ]
        ):
            messages.error(request, "Please fill in all required fields.")
            return redirect("add_car")

        # Validate year
        try:
            year = int(year_input)
            current_year = timezone.localdate().year

            if year < 1886 or year > current_year + 1:
                raise ValueError

        except (ValueError, TypeError):
            messages.error(request, "Please enter a valid car year.")
            return redirect("add_car")

        # Validate daily rate
        try:
            daily_rate = Decimal(daily_rate_input)

        except (InvalidOperation, TypeError):
            messages.error(request, "Invalid daily rate.")
            return redirect("add_car")

        if not daily_rate.is_finite() or daily_rate <= 0:
            messages.error(request, "Daily rate must be greater than zero.")
            return redirect("add_car")

        # Check plate number uniqueness
        if Car.objects.filter(plate_number=plate_number).exists():
            messages.error(request, "This plate number already exists.")
            return redirect("add_car")

        # Validate category and office
        category = get_object_or_404(CarCategory, category_id=category_id)

        office = get_object_or_404(Office, office_id=office_id)

        Car.objects.create(
            brand=brand,
            model=model,
            year=year,
            color=color,
            plate_number=plate_number,
            daily_rate=daily_rate,
            category=category,
            office=office,
            status="Active",
        )

        messages.success(request, "Car added successfully.")

        return redirect("manage_cars")

    return render(
        request,
        "rental/add_car.html",
        {
            "categories": categories,
            "offices": offices,
        },
    )


@role_required(["Admin"])
@require_POST
def update_car_status(request, car_id):
    """
    Update the operational status of a car.

    A car cannot be marked as Maintenance or Out Of Service
    while it is currently rented.
    """

    new_status = request.POST.get("status")

    if new_status not in CAR_STATUSES:
        messages.error(request, "Invalid car status.")
        return redirect("manage_cars")

    with transaction.atomic():

        car = get_object_or_404(Car.objects.select_for_update(), car_id=car_id)

        active_rental_exists = Reservation.objects.filter(
            car=car, status="In Progress", rental__actual_return_date__isnull=True
        ).exists()

        if active_rental_exists and new_status != "Active":
            messages.error(
                request,
                "You cannot change the status of a car "
                "while it is currently rented.",
            )
            return redirect("manage_cars")

        car.status = new_status

        car.save(update_fields=["status"])

    messages.success(request, "Car status updated successfully.")

    return redirect("manage_cars")


@role_required(["Admin"])
@require_POST
def delete_car(request, car_id):
    """
    Delete a car only if it has no reservation history.
    """

    car = get_object_or_404(Car, car_id=car_id)

    if Reservation.objects.filter(car=car).exists():
        messages.error(
            request, "This car cannot be deleted because it has reservations."
        )
        return redirect("manage_cars")

    car.delete()

    messages.success(request, "Car deleted successfully.")

    return redirect("manage_cars")


@role_required(["Admin"])
def edit_car(request, car_id):
    """
    Edit existing car information.

    The form receives the existing car object.
    The Admin can update only the fields that need correction.
    """

    car = get_object_or_404(Car, car_id=car_id)

    categories = CarCategory.objects.all()
    offices = Office.objects.all()

    if request.method == "POST":

        brand = request.POST.get("brand", "").strip()
        model = request.POST.get("model", "").strip()
        year_input = request.POST.get("year", "").strip()
        color = request.POST.get("color", "").strip()

        plate_number = request.POST.get("plate_number", "").strip().upper()

        daily_rate_input = request.POST.get("daily_rate", "").strip()

        category_id = request.POST.get("category_id")
        office_id = request.POST.get("office_id")

        if not all(
            [
                brand,
                model,
                year_input,
                color,
                plate_number,
                daily_rate_input,
                category_id,
                office_id,
            ]
        ):
            messages.error(request, "Please fill in all required fields.")
            return redirect("edit_car", car_id=car_id)

        # Validate year
        try:
            year = int(year_input)
            current_year = timezone.localdate().year

            if year < 1886 or year > current_year + 1:
                raise ValueError

        except (ValueError, TypeError):
            messages.error(request, "Please enter a valid car year.")
            return redirect("edit_car", car_id=car_id)

        # Validate daily rate
        try:
            daily_rate = Decimal(daily_rate_input)

        except (InvalidOperation, TypeError):
            messages.error(request, "Invalid daily rate.")
            return redirect("edit_car", car_id=car_id)

        if not daily_rate.is_finite() or daily_rate <= 0:
            messages.error(request, "Daily rate must be greater than zero.")
            return redirect("edit_car", car_id=car_id)

        # Check plate number uniqueness
        if (
            Car.objects.filter(plate_number=plate_number)
            .exclude(car_id=car_id)
            .exists()
        ):
            messages.error(request, "This plate number is already used by another car.")
            return redirect("edit_car", car_id=car_id)

        category = get_object_or_404(CarCategory, category_id=category_id)

        office = get_object_or_404(Office, office_id=office_id)

        with transaction.atomic():

            locked_car = get_object_or_404(
                Car.objects.select_for_update(), car_id=car_id
            )

            # Prevent changing the office during an active rental
            active_rental_exists = Reservation.objects.filter(
                car=locked_car,
                status="In Progress",
                rental__actual_return_date__isnull=True,
            ).exists()

            if active_rental_exists and locked_car.office_id != office.office_id:
                messages.error(
                    request,
                    "You cannot change the car's office "
                    "while it is currently rented.",
                )
                return redirect("edit_car", car_id=car_id)

            locked_car.brand = brand
            locked_car.model = model
            locked_car.year = year
            locked_car.color = color
            locked_car.plate_number = plate_number
            locked_car.daily_rate = daily_rate
            locked_car.category = category
            locked_car.office = office

            # Status is intentionally not changed here
            locked_car.save()

    if request.method == "POST":

        messages.success(request, "Car updated successfully.")

        return redirect("manage_cars")

    return render(
        request,
        "rental/edit_car.html",
        {
            "car": car,
            "categories": categories,
            "offices": offices,
        },
    )


# ============================================================
# 4. OFFICE MANAGEMENT - ADMIN
# ============================================================


@role_required(["Admin"])
def manage_offices(request):
    """
    Display all company offices.
    """

    offices = Office.objects.all().order_by("office_id")

    return render(request, "rental/manage_offices.html", {"offices": offices})


@role_required(["Admin"])
def add_office(request):
    """
    Add a new office.

    Egyptian mobile number format:
    010 / 011 / 012 / 015 + 8 digits.
    """

    if request.method == "POST":

        office_name = request.POST.get("office_name", "").strip()

        city = request.POST.get("city", "").strip()
        address = request.POST.get("address", "").strip()

        phone_number = request.POST.get("phone_number", "").strip()

        if not all(
            [
                office_name,
                city,
                address,
                phone_number,
            ]
        ):
            messages.error(request, "Please fill in all required fields.")
            return redirect("add_office")

        if not re.fullmatch(r"01[0125]\d{8}", phone_number):
            messages.error(request, "Invalid Egyptian phone number.")
            return redirect("add_office")

        if Office.objects.filter(phone_number=phone_number).exists():
            messages.error(request, "This phone number already exists.")
            return redirect("add_office")

        Office.objects.create(
            office_name=office_name,
            city=city,
            address=address,
            phone_number=phone_number,
        )

        messages.success(request, "Office added successfully.")

        return redirect("manage_offices")

    return render(request, "rental/add_office.html")


@role_required(["Admin"])
def edit_office(request, office_id):
    """
    Edit an existing office.
    """

    office = get_object_or_404(Office, office_id=office_id)

    if request.method == "POST":

        office_name = request.POST.get("office_name", "").strip()

        city = request.POST.get("city", "").strip()
        address = request.POST.get("address", "").strip()

        phone_number = request.POST.get("phone_number", "").strip()

        if not all(
            [
                office_name,
                city,
                address,
                phone_number,
            ]
        ):
            messages.error(request, "Please fill in all required fields.")
            return redirect("edit_office", office_id=office_id)

        if not re.fullmatch(r"01[0125]\d{8}", phone_number):
            messages.error(request, "Invalid Egyptian phone number.")
            return redirect("edit_office", office_id=office_id)

        if (
            Office.objects.filter(phone_number=phone_number)
            .exclude(office_id=office_id)
            .exists()
        ):
            messages.error(
                request, "This phone number is already used by another office."
            )
            return redirect("edit_office", office_id=office_id)

        office.office_name = office_name
        office.city = city
        office.address = address
        office.phone_number = phone_number

        office.save()

        messages.success(request, "Office updated successfully.")

        return redirect("manage_offices")

    return render(request, "rental/edit_office.html", {"office": office})


@role_required(["Admin"])
@require_POST
def delete_office(request, office_id):
    """
    Delete an office only if it is not used by cars
    or reservation records.
    """

    office = get_object_or_404(Office, office_id=office_id)

    if Car.objects.filter(office=office).exists():
        messages.error(request, "This office cannot be deleted because it has cars.")
        return redirect("manage_offices")

    if (
        Reservation.objects.filter(pickup_office=office).exists()
        or Reservation.objects.filter(return_office=office).exists()
    ):
        messages.error(
            request, "This office cannot be deleted because it is used in reservations."
        )
        return redirect("manage_offices")

    office.delete()

    messages.success(request, "Office deleted successfully.")

    return redirect("manage_offices")


# ============================================================
# 5. CUSTOMER CAR CATALOG
# ============================================================


@role_required(["Customer", "Admin"])
def customer_cars(request):
    """
    Display all cars grouped by category, with search, category, office,
    availability, sorting, and optional date-range availability checks.
    """

    pickup_office_id = request.GET.get("pickup_office", "").strip()
    return_office_id = request.GET.get("return_office", "").strip()
    pickup_date_input = request.GET.get("pickup_date", "").strip()
    return_date_input = request.GET.get("return_date", "").strip()

    query_text = request.GET.get("q", "").strip()
    category_filter_id = request.GET.get("category", "").strip()
    office_filter_id = request.GET.get("office", "").strip() or pickup_office_id
    availability_filter = request.GET.get("availability", "").strip()
    sort_by = request.GET.get("sort", "name_asc").strip()

    search_performed = False
    office_only_filter = False
    pickup_office = None
    return_office = None
    pickup_date = None
    return_date = None

    order_map = {
        "price_asc": ("daily_rate", "brand", "model"),
        "price_desc": ("-daily_rate", "brand", "model"),
        "year_desc": ("-year", "brand", "model"),
        "name_asc": ("brand", "model"),
    }
    car_ordering = order_map.get(sort_by, ("brand", "model"))

    car_qs = Car.objects.select_related("office", "category")
    if query_text:
        car_qs = car_qs.filter(
            Q(brand__icontains=query_text)
            | Q(model__icontains=query_text)
            | Q(plate_number__icontains=query_text)
            | Q(color__icontains=query_text)
        )
    if office_filter_id:
        car_qs = car_qs.filter(office_id=office_filter_id)
        office_only_filter = True
    if availability_filter == "available" and not (pickup_date_input and return_date_input):
        car_qs = car_qs.filter(status="Active")
    elif availability_filter == "unavailable" and not (pickup_date_input and return_date_input):
        car_qs = car_qs.exclude(status="Active")

    car_qs = car_qs.order_by(*car_ordering)

    categories_qs = CarCategory.objects.all().order_by("category_name")
    if category_filter_id:
        categories_qs = categories_qs.filter(category_id=category_filter_id)

    categories = list(
        categories_qs.prefetch_related(Prefetch("car_set", queryset=car_qs))
    )

    has_any_date = bool(pickup_date_input or return_date_input)
    has_both_dates = bool(pickup_date_input and return_date_input)

    if has_any_date and not has_both_dates:
        messages.error(request, "Please select both pickup date and return date.")
    elif has_both_dates:
        if not pickup_office_id or not return_office_id:
            messages.error(
                request,
                "Please select pickup office, return office, pickup date and return date.",
            )
        else:
            try:
                pickup_date = datetime.strptime(pickup_date_input, "%Y-%m-%d")
                return_date = datetime.strptime(return_date_input, "%Y-%m-%d")
                pickup_date = timezone.make_aware(pickup_date)
                return_date = timezone.make_aware(return_date)
            except (ValueError, TypeError):
                messages.error(request, "Invalid date format.")
                pickup_date = None
                return_date = None

            if pickup_date and return_date:
                if pickup_date <= timezone.now():
                    messages.error(request, "Pickup date must be in the future.")
                    pickup_date = None
                    return_date = None
                elif return_date <= pickup_date:
                    messages.error(request, "Return date must be after pickup date.")
                    pickup_date = None
                    return_date = None

            if pickup_date and return_date:
                pickup_office = Office.objects.filter(office_id=pickup_office_id).first()
                return_office = Office.objects.filter(office_id=return_office_id).first()
                if not pickup_office or not return_office:
                    messages.error(request, "Please select valid offices.")
                    pickup_office = None
                    return_office = None

            if pickup_date and return_date and pickup_office and return_office:
                search_performed = True
                for category in categories:
                    filtered_cars = []
                    for car in category.car_set.all():
                        car.is_available_for_search = False
                        car.unavailable_reason = ""

                        if car.status != "Active":
                            car.unavailable_reason = "This car is not operational."
                        elif car.office_id != pickup_office.office_id:
                            car.unavailable_reason = "This car is located at another office."
                        elif has_reservation_conflict(car, pickup_date, return_date):
                            car.unavailable_reason = (
                                "This car is already reserved or currently rented during the selected period."
                            )
                        else:
                            car.is_available_for_search = True

                        if availability_filter == "available" and not car.is_available_for_search:
                            continue
                        if availability_filter == "unavailable" and car.is_available_for_search:
                            continue
                        filtered_cars.append(car)
                    category.filtered_cars = filtered_cars
    else:
        if pickup_office_id:
            pickup_office = Office.objects.filter(office_id=pickup_office_id).first()
        if return_office_id:
            return_office = Office.objects.filter(office_id=return_office_id).first()

    for category in categories:
        if not hasattr(category, "filtered_cars"):
            category.filtered_cars = list(category.car_set.all())

    context = {
        "categories": categories,
        "all_categories": CarCategory.objects.all().order_by("category_name"),
        "search_performed": search_performed,
        "office_only_filter": office_only_filter and not search_performed,
        "pickup_office": pickup_office,
        "return_office": return_office,
        "pickup_date": pickup_date_input,
        "return_date": return_date_input,
        "query_text": query_text,
        "category_filter_id": category_filter_id,
        "office_filter_id": office_filter_id,
        "availability_filter": availability_filter,
        "sort_by": sort_by,
        "offices": Office.objects.all().order_by("office_name"),
    }

    return render(request, "rental/customer_cars.html", context)


# ============================================================
# 6. CAR DETAILS - CUSTOMER
# ============================================================


@role_required(["Customer", "Admin"])
def car_details(request, car_id):
    """
    Display complete information about a selected car.
    """

    car = get_object_or_404(
        Car.objects.select_related("category", "office"), car_id=car_id
    )

    return render(request, "rental/car_details.html", {"car": car})


# ============================================================
# 7. CREATE RESERVATION - CUSTOMER
# ============================================================


@role_required(["Customer"])
def create_reservation(request, car_id):
    """
    Create a new reservation.

    Customer selects pickup and return dates and offices.
    Customer ID is taken from the logged-in user.
    Reservation starts as Pending.
    Total cost is calculated by the system.
    """

    car = get_object_or_404(
        Car.objects.select_related("category", "office"), car_id=car_id
    )

    offices = Office.objects.all()

    if car.status != "Active":

        messages.error(request, "This car is currently unavailable for reservation.")

        return redirect("car_details", car_id=car_id)

    if request.method == "POST":

        pickup_date_input = request.POST.get("pickup_date")

        return_date_input = request.POST.get("return_date")

        pickup_office_id = request.POST.get("pickup_office")

        return_office_id = request.POST.get("return_office")

        if not all(
            [
                pickup_date_input,
                return_date_input,
                pickup_office_id,
                return_office_id,
            ]
        ):

            messages.error(request, "Please fill in all required fields.")

            return redirect("create_reservation", car_id=car_id)

        # Parse dates
        try:

            pickup_date = datetime.strptime(pickup_date_input, "%Y-%m-%d")

            return_date = datetime.strptime(return_date_input, "%Y-%m-%d")

            pickup_date = timezone.make_aware(pickup_date)

            return_date = timezone.make_aware(return_date)

        except (ValueError, TypeError):

            messages.error(request, "Invalid date format.")

            return redirect("create_reservation", car_id=car_id)

        # Validate dates
        if pickup_date <= timezone.now():

            messages.error(request, "Pickup date must be in the future.")

            return redirect("create_reservation", car_id=car_id)

        if return_date <= pickup_date:

            messages.error(request, "Return date must be after pickup date.")

            return redirect("create_reservation", car_id=car_id)

        # Validate offices
        pickup_office = get_object_or_404(Office, office_id=pickup_office_id)

        return_office = get_object_or_404(Office, office_id=return_office_id)

        # Check current office
        if pickup_office.office_id != car.office_id:

            messages.error(
                request, "This car must be picked up from its current office."
            )

            return redirect("car_details", car_id=car_id)

        with transaction.atomic():

            locked_car = get_object_or_404(
                Car.objects.select_for_update(), car_id=car_id
            )

            # Recheck operational status
            if locked_car.status != "Active":

                messages.error(
                    request, "This car is currently unavailable for reservation."
                )

                return redirect("car_details", car_id=car_id)

            # Recheck office
            if locked_car.office_id != pickup_office.office_id:

                messages.error(
                    request,
                    "The car's current office has changed. "
                    "Please refresh and try again.",
                )

                return redirect("car_details", car_id=car_id)

            # Check reservation conflicts
            if has_reservation_conflict(locked_car, pickup_date, return_date):

                messages.error(
                    request,
                    "This car is already reserved or currently rented "
                    "during the selected period.",
                )

                return redirect("car_details", car_id=car_id)

            # Calculate rental duration
            rental_days = (return_date.date() - pickup_date.date()).days

            rental_days = max(rental_days, 1)

            total_cost = locked_car.daily_rate * rental_days

            # Create reservation
            reservation = Reservation.objects.create(
                customer=request.user,
                car=locked_car,
                pickup_office=pickup_office,
                return_office=return_office,
                pickup_date=pickup_date,
                return_date=return_date,
                total_cost=total_cost,
                status="Pending",
            )

        messages.success(
            request,
            f"Reservation #{reservation.reservation_id} " "created successfully!",
        )

        return redirect(
            "reservation_details", reservation_id=reservation.reservation_id
        )

    return render(
        request,
        "rental/create_reservation.html",
        {
            "car": car,
            "offices": offices,
            "pickup_office": car.office,
        },
    )


# ============================================================
# 8. CUSTOMER RESERVATIONS
# ============================================================


@role_required(["Customer", "Admin"])
def my_reservations(request):
    """
    Display reservations belonging only to the logged-in user, with paid and remaining amounts.
    """

    reservations = list(
        Reservation.objects.filter(customer=request.user)
        .select_related("car", "pickup_office", "return_office")
        .order_by("-reservation_date")
    )

    for res in reservations:
        summary = get_reservation_financial_summary(res)
        res.paid_amount = summary["total_paid"]
        res.remaining_amount = summary["remaining_amount"]
        res.total_due_amount = summary["total_due"]

    return render(
        request, "rental/my_reservations.html", {"reservations": reservations}
    )


# ============================================================
# 9. CUSTOMER RESERVATION DETAILS
# ============================================================


@role_required(["Customer", "Admin"])
def reservation_details(request, reservation_id):
    """
    Display reservation details and payment history.

    Customers can access only their own reservations.
    """

    reservation = get_object_or_404(
        Reservation.objects.select_related(
            "customer", "car", "car__category", "pickup_office", "return_office"
        ),
        reservation_id=reservation_id,
        customer=request.user,
    )

    payments = reservation.payments.all().order_by("-payment_date")

    financial_summary = get_reservation_financial_summary(reservation)

    context = {
        "reservation": reservation,
        "payments": payments,
        **financial_summary,
    }

    return render(request, "rental/reservation_details.html", context)


# ============================================================
# 10. CANCEL RESERVATION - CUSTOMER
# ============================================================


@role_required(["Customer", "Admin"])
@require_POST
def cancel_reservation(request, reservation_id):
    """
    Allow a customer to cancel their own Pending or Confirmed
    reservation before its pickup date.
    """

    with transaction.atomic():

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(),
            reservation_id=reservation_id,
            customer=request.user,
        )

        if reservation.status not in ["Pending", "Confirmed"]:
            messages.error(request, "This reservation cannot be cancelled.")
            return redirect("reservation_details", reservation_id=reservation_id)

        if reservation.pickup_date <= timezone.now():
            messages.error(
                request, "You cannot cancel a reservation that has already started."
            )
            return redirect("reservation_details", reservation_id=reservation_id)

        reservation.status = "Cancelled"

        reservation.save(update_fields=["status"])

    messages.success(request, "Reservation cancelled successfully.")

    return redirect("my_reservations")


# ============================================================
# 11. MANAGE RESERVATIONS - ADMIN
# ============================================================


@role_required(["Admin"])
def manage_reservations(request):
    """
    Display all reservations grouped by month and year.

    Newest month appears first.
    """

    reservations = Reservation.objects.select_related(
        "customer", "car", "pickup_office", "return_office"
    ).order_by("-reservation_date")

    monthly_reservations = defaultdict(list)

    for reservation in reservations:

        month_key = reservation.reservation_date.strftime("%Y-%m")

        monthly_reservations[month_key].append(reservation)

    monthly_groups = []

    for month_key, month_reservations in monthly_reservations.items():

        month_date = month_reservations[0].reservation_date

        monthly_groups.append(
            {
                "month": month_date.strftime("%B %Y"),
                "reservations": month_reservations,
            }
        )

    return render(
        request, "rental/manage_reservations.html", {"monthly_groups": monthly_groups}
    )


# ============================================================
# 12. RECORD PAYMENT
# ============================================================


@role_required(["Customer", "Admin", "Employee"])
@require_POST
def record_payment(request, reservation_id):
    """
    Record a payment for a reservation.

    Customer:
        Online payment only.
        Payment starts as Pending.

    Admin / Employee:
        Cash or Card.
        Payment starts as Completed.

    Payment cannot exceed the remaining amount.
    """

    if request.user.role == "Customer":

        reservation = get_object_or_404(
            Reservation, reservation_id=reservation_id, customer=request.user
        )

    else:

        reservation = get_object_or_404(Reservation, reservation_id=reservation_id)

    payment_method = request.POST.get("payment_method")
    amount_input = request.POST.get("amount", "").strip()

    # Validate payment method
    is_owner_online_payment = (
        payment_method == CUSTOMER_PAYMENT_METHOD
        and reservation.customer_id == request.user.pk
    )
    if request.user.role == "Customer":
        if payment_method != CUSTOMER_PAYMENT_METHOD:
            messages.error(request, "Customers can only pay online.")
            return redirect("reservation_details", reservation_id=reservation_id)
    elif not is_owner_online_payment:
        if payment_method not in STAFF_PAYMENT_METHODS:
            messages.error(request, "Invalid payment method.")
            return redirect("staff_reservation_details", reservation_id=reservation_id)

    # Validate amount
    try:
        amount = Decimal(amount_input)

    except (InvalidOperation, TypeError):
        messages.error(request, "Please enter a valid payment amount.")
        return reservation_details_redirect(request, reservation_id)

    if not amount.is_finite() or amount <= 0:
        messages.error(request, "Payment amount must be greater than zero.")
        return reservation_details_redirect(request, reservation_id)

    with transaction.atomic():

        # Lock reservation to prevent simultaneous overpayment
        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), reservation_id=reservation_id
        )

        # Recheck customer ownership
        if (
            request.user.role == "Customer"
            and reservation.customer_id != request.user.pk
        ):
            messages.error(request, "You cannot access this reservation.")
            return redirect("my_reservations")

        if reservation.status == "Cancelled":
            messages.error(
                request, "Payments cannot be recorded for cancelled reservations."
            )
            return reservation_details_redirect(request, reservation_id)

        financial_summary = get_reservation_financial_summary(reservation)

        remaining_amount = financial_summary["remaining_amount"]

        if remaining_amount <= 0 or amount > remaining_amount:
            messages.error(
                request,
                f"Payment cannot exceed the remaining amount: " f"{remaining_amount}.",
            )
            return reservation_details_redirect(request, reservation_id)

        payment_status = (
            "Pending" if payment_method == CUSTOMER_PAYMENT_METHOD else "Completed"
        )

        Payment.objects.create(
            reservation=reservation,
            amount=amount,
            payment_method=payment_method,
            payment_status=payment_status,
        )

    if payment_status == "Pending":

        messages.success(
            request,
            "Online payment request created successfully. " "Waiting for confirmation.",
        )

    else:

        messages.success(request, "Payment recorded successfully.")

    return reservation_details_redirect(request, reservation_id)


# ============================================================
# 13. CONFIRM ONLINE PAYMENT
# ============================================================


@role_required(["Admin", "Employee"])
@require_POST
def confirm_payment(request, payment_id):
    """
    Confirm a Pending Online payment.

    Only Admin and Employee can confirm payments.
    """

    with transaction.atomic():

        # Get the reservation ID first without locking the payment
        payment_reference = get_object_or_404(
            Payment.objects.only("payment_id", "reservation_id"), payment_id=payment_id
        )

        # Lock reservation first to maintain consistent lock order
        reservation = get_object_or_404(
            Reservation.objects.select_for_update(),
            reservation_id=payment_reference.reservation_id,
        )

        # Lock payment after reservation
        payment = get_object_or_404(
            Payment.objects.select_for_update(),
            payment_id=payment_id,
            reservation=reservation,
        )

        if reservation.status == "Cancelled":
            messages.error(
                request, "Payments for cancelled reservations cannot be confirmed."
            )
            return redirect(
                "staff_reservation_details", reservation_id=reservation.reservation_id
            )

        if payment.payment_status != "Pending":
            messages.error(request, "This payment cannot be confirmed.")
            return redirect(
                "staff_reservation_details", reservation_id=reservation.reservation_id
            )

        if payment.payment_method != "Online":
            messages.error(request, "Only pending online payments can be confirmed.")
            return redirect(
                "staff_reservation_details", reservation_id=reservation.reservation_id
            )

        total_paid = get_completed_payments_total(reservation)

        additional_charges = get_reservation_additional_charges(reservation)

        remaining_amount = reservation.total_cost + additional_charges - total_paid

        if payment.amount > remaining_amount:
            messages.error(
                request, "This payment exceeds the remaining reservation amount."
            )
            return redirect(
                "staff_reservation_details", reservation_id=reservation.reservation_id
            )

        payment.payment_status = "Completed"

        payment.save(update_fields=["payment_status"])

    messages.success(request, "Payment confirmed successfully.")

    return redirect(
        "staff_reservation_details", reservation_id=reservation.reservation_id
    )


# ============================================================
# 14. MANAGE PAYMENTS - ADMIN
# ============================================================


@role_required(["Admin"])
def manage_payments(request):
    """
    Display all payments in the system.
    """

    payments = Payment.objects.select_related(
        "reservation", "reservation__customer", "reservation__car"
    ).order_by("-payment_date")

    return render(request, "rental/manage_payments.html", {"payments": payments})


# ============================================================
# 15. CUSTOMER PAYMENTS
# ============================================================


@role_required(["Customer", "Admin"])
def my_payments(request):
    """
    Display all payments belonging to the logged-in customer.
    """

    payments = (
        Payment.objects.filter(reservation__customer=request.user)
        .select_related("reservation", "reservation__car")
        .order_by("-payment_date")
    )

    return render(request, "rental/my_payments.html", {"payments": payments})


# ============================================================
# 16. START RENTAL - PICKUP CAR
# ============================================================


@role_required(["Employee"])
@require_POST
def start_rental(request, reservation_id):
    """
    Record the actual pickup of a car.

    Reservation must be Confirmed.
    Pickup date must have arrived.
    Car must be Active.
    A reservation can have only one Rental record.

    The logged-in employee is recorded as pickup employee.
    """

    with transaction.atomic():

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), reservation_id=reservation_id
        )

        if reservation.status != "Confirmed":
            messages.error(request, "Only confirmed reservations can be picked up.")
            return staff_redirect(request)

        if reservation.pickup_date > timezone.now():
            messages.error(request, "The pickup date has not arrived yet.")
            return staff_redirect(request)

        car = get_object_or_404(
            Car.objects.select_for_update(), car_id=reservation.car_id
        )

        if car.status != "Active":
            messages.error(
                request, "This car is not operational and cannot be picked up."
            )
            return staff_redirect(request)

        if car.office_id != reservation.pickup_office_id:
            messages.error(
                request, "This car is not currently available at the pickup office."
            )
            return staff_redirect(request)

        if Rental.objects.filter(reservation=reservation).exists():
            messages.error(request, "This reservation already has a rental record.")
            return staff_redirect(request)

        Rental.objects.create(
            reservation=reservation,
            actual_pickup_date=timezone.now(),
            pickup_employee=request.user,
        )

        reservation.status = "In Progress"

        reservation.save(update_fields=["status"])

    messages.success(request, "Car pickup recorded successfully.")

    return staff_redirect(request)


# ============================================================
# 17. RETURN RENTAL - RETURN CAR
# ============================================================


@role_required(["Employee"])
@require_http_methods(["GET", "POST"])
def return_rental(request, reservation_id):
    """
    Display the car return form (GET).
    Record the actual car return (POST).
    """

    # ========================================================
    # GET: DISPLAY RETURN FORM
    # ========================================================

    if request.method == "GET":

        reservation = get_object_or_404(
            Reservation.objects.select_related("car", "return_office", "customer"),
            reservation_id=reservation_id,
        )

        if reservation.status != "In Progress":
            messages.error(request, "This reservation is not currently in progress.")
            return staff_redirect(request)

        rental = get_object_or_404(Rental, reservation=reservation)

        if rental.actual_return_date is not None:
            messages.error(request, "This car has already been returned.")
            return staff_redirect(request)

        return render(
            request,
            "rental/return_rental.html",
            {
                "reservation": reservation,
                "rental": rental,
            },
        )

    # ========================================================
    # POST: PROCESS CAR RETURN
    # ========================================================

    return_condition = request.POST.get("return_condition", "").strip()

    additional_charges_input = request.POST.get("additional_charges", "0").strip()

    # Validate additional charges
    try:
        additional_charges = Decimal(additional_charges_input)
    except (InvalidOperation, TypeError):
        messages.error(request, "Invalid additional charges.")
        return staff_redirect(request)

    if not additional_charges.is_finite() or additional_charges < 0:
        messages.error(request, "Additional charges cannot be negative.")
        return staff_redirect(request)

    # Validate return condition
    if not return_condition:
        messages.error(request, "Please enter the car return condition.")
        return staff_redirect(request)

    # Process return atomically
    with transaction.atomic():

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), reservation_id=reservation_id
        )

        rental = get_object_or_404(
            Rental.objects.select_for_update(), reservation=reservation
        )

        car = get_object_or_404(
            Car.objects.select_for_update(), car_id=reservation.car_id
        )

        if reservation.status != "In Progress":
            messages.error(request, "This reservation is not currently in progress.")
            return staff_redirect(request)

        if rental.actual_return_date is not None:
            messages.error(request, "This car has already been returned.")
            return staff_redirect(request)

        # Record actual return information
        rental.actual_return_date = timezone.now()
        rental.return_employee = request.user
        rental.return_condition = return_condition
        rental.additional_charges = additional_charges

        rental.save(
            update_fields=[
                "actual_return_date",
                "return_employee",
                "return_condition",
                "additional_charges",
            ]
        )

        # Complete reservation
        reservation.status = "Completed"
        reservation.save(update_fields=["status"])

        # Move car to its return office
        car.office_id = reservation.return_office_id
        car.save(update_fields=["office"])

    messages.success(request, "Car returned successfully.")

    return staff_redirect(request)


# ============================================================
# 18. EMPLOYEE RENTALS
# ============================================================


@role_required(["Employee"])
def employee_rentals(request):
    """
    Display reservations that require employee action.

    Confirmed reservations:
        Cars waiting for pickup.

    In Progress reservations:
        Cars currently rented and waiting for return.
    """

    confirmed_reservations = (
        Reservation.objects.filter(status="Confirmed")
        .select_related("customer", "car", "pickup_office", "return_office")
        .order_by("pickup_date")
    )

    active_rentals = (
        Reservation.objects.filter(status="In Progress")
        .select_related("customer", "car", "pickup_office", "return_office", "rental")
        .order_by("return_date")
    )

    context = {
        "confirmed_reservations": confirmed_reservations,
        "active_rentals": active_rentals,
    }

    return render(request, "rental/employee_rentals.html", context)


# ============================================================
# 19. CONFIRM RESERVATION - ADMIN / EMPLOYEE
# ============================================================


@role_required(["Admin", "Employee"])
@require_POST
def confirm_reservation(request, reservation_id):
    """
    Confirm a Pending reservation.

    Before confirmation, the system checks:
    - Reservation status
    - Car operational status
    - Car availability during the selected period
    """

    with transaction.atomic():

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), reservation_id=reservation_id
        )

        if reservation.status != "Pending":
            messages.error(request, "Only pending reservations can be confirmed.")
            return staff_redirect(request)

        car = get_object_or_404(
            Car.objects.select_for_update(), car_id=reservation.car_id
        )

        if car.status != "Active":
            messages.error(request, "This car is not available for rental.")
            return staff_redirect(request)

        if has_reservation_conflict(
            car,
            reservation.pickup_date,
            reservation.return_date,
            exclude_reservation_id=reservation.reservation_id,
        ):
            messages.error(
                request,
                "This car has another reservation or is currently rented "
                "during the selected period.",
            )
            return staff_redirect(request)

        reservation.status = "Confirmed"

        reservation.save(update_fields=["status"])

    messages.success(request, "Reservation confirmed successfully.")

    return staff_redirect(request)


# ============================================================
# 20. CANCEL RESERVATION - ADMIN / EMPLOYEE
# ============================================================


@role_required(["Admin", "Employee"])
@require_POST
def admin_cancel_reservation(request, reservation_id):
    """
    Allow Admin and Employee to cancel Pending or Confirmed
    reservations.
    """

    with transaction.atomic():

        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), reservation_id=reservation_id
        )
        if request.user.role == "Employee" and reservation.status != "Pending":
            return redirect("pending_requests")

        if reservation.status not in ["Pending", "Confirmed"]:
            messages.error(request, "This reservation cannot be cancelled.")
            return staff_redirect(request)

        reservation.status = "Cancelled"

        reservation.save(update_fields=["status"])

    messages.success(request, "Reservation cancelled successfully.")

    return staff_redirect(request)


# ============================================================
# 21. STAFF RESERVATION DETAILS
# ============================================================


@role_required(["Admin", "Employee"])
def staff_reservation_details(request, reservation_id):
    """
    Display complete reservation information for Admin and Employee.

    Includes:
    - Customer information
    - Car information
    - Pickup and return offices
    - Payment history
    - Rental information
    - Pickup and return employees
    - Financial summary
    """

    reservation = get_object_or_404(
        Reservation.objects.select_related(
            "customer", "car", "car__category", "pickup_office", "return_office"
        ),
        reservation_id=reservation_id,
    )

    payments = reservation.payments.all().order_by("-payment_date")

    rental = (
        Rental.objects.select_related("pickup_employee", "return_employee")
        .filter(reservation=reservation)
        .first()
    )

    financial_summary = get_reservation_financial_summary(reservation)

    context = {
        "reservation": reservation,
        "payments": payments,
        "rental": rental,
        **financial_summary,
    }

    return render(request, "rental/staff_reservation_details.html", context)


# ============================================================
# 22. EMPLOYEE PAYMENTS
# ============================================================


@role_required(["Employee"])
def employee_payments(request):
    """
    Display payments for Employee review and pending online payment confirmation.
    """

    status_filter = request.GET.get("status", "").strip()
    payments_qs = Payment.objects.select_related(
        "reservation", "reservation__customer", "reservation__car"
    ).order_by("-payment_date")

    if status_filter in ["Pending", "Completed", "Failed", "Refunded"]:
        payments_qs = payments_qs.filter(payment_status=status_filter)

    pending_online_count = Payment.objects.filter(
        payment_method="Online", payment_status="Pending"
    ).count()

    return render(
        request,
        "rental/employee_payments.html",
        {
            "payments": payments_qs,
            "status_filter": status_filter,
            "pending_online_count": pending_online_count,
        },
    )


# ============================================================
# 23. EMPLOYEE - FIND RESERVATION BY PHONE NUMBER
# ============================================================


@role_required(["Employee"])
def find_reservation(request):
    """
    Allow Employee to search for a customer by Egyptian phone number
    and view all of their reservations and valid operational actions.
    """

    phone_query = request.GET.get("phone", "").strip()
    customer = None
    reservations = []
    search_submitted = "phone" in request.GET
    error_message = None

    if search_submitted:
        if not phone_query:
            error_message = "Please enter a customer phone number."
        elif not re.fullmatch(r"01[0125]\d{8}", phone_query):
            error_message = "Invalid Egyptian phone number. Format must be 010/011/012/015 followed by 8 digits."
        else:
            customer = User.objects.filter(
                phone_number=phone_query, role="Customer"
            ).first()
            if not customer:
                error_message = f"No customer found with phone number {phone_query}."
            else:
                now = timezone.now()
                res_qs = (
                    Reservation.objects.filter(customer=customer)
                    .select_related("car", "pickup_office", "return_office")
                    .order_by("-reservation_date")
                )
                for res in res_qs:
                    summary = get_reservation_financial_summary(res)
                    res.paid_amount = summary["total_paid"]
                    res.remaining_amount = summary["remaining_amount"]
                    res.total_due_amount = summary["total_due"]

                    if res.status == "Cancelled":
                        res.payment_status_label = "Cancelled"
                    elif summary["remaining_amount"] <= Decimal("0.00"):
                        res.payment_status_label = "Paid"
                    elif summary["total_paid"] > Decimal("0.00"):
                        res.payment_status_label = "Partial"
                    else:
                        res.payment_status_label = "Unpaid"

                    res.can_start_rental = (
                        res.status == "Confirmed"
                        and res.pickup_date <= now
                        and res.car.status == "Active"
                        and res.car.office_id == res.pickup_office_id
                        and not Rental.objects.filter(reservation=res).exists()
                    )
                    res.can_return_car = res.status == "In Progress"
                    res.can_record_payment = (
                        res.status != "Cancelled"
                        and summary["remaining_amount"] > Decimal("0.00")
                    )
                    reservations.append(res)

    context = {
        "phone_query": phone_query,
        "customer": customer,
        "reservations": reservations,
        "search_submitted": search_submitted,
        "error_message": error_message,
    }

    return render(request, "rental/find_reservation.html", context)
