from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    login as auth_login,
    logout,
    update_session_auth_hash,
)
from django.views.decorators.http import require_POST
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db.models import Count, Q, Sum
from django.utils import timezone
from decimal import Decimal

from .models import User
from .decorators import role_required
from rental.models import Car, CarCategory, Office, Payment, Rental, Reservation

import re

# HOME


def home(request):
    popular_cars = (
        Car.objects.filter(status="Active")
        .select_related("category", "office")
        .annotate(
            reservation_count=Count(
                "reservation",
                filter=~Q(reservation__status="Cancelled"),
            )
        )
        .order_by("-reservation_count", "daily_rate")[:4]
    )

    offices = Office.objects.all().order_by("office_name")

    context = {
        "popular_cars": popular_cars,
        "offices": offices,
    }

    return render(request, "accounts/home.html", context)


# ==========================================
# AUTHENTICATION
# ==========================================


def register(request):

    if request.method == "POST":

        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        phone_number = request.POST.get("phone_number", "").strip()
        address = request.POST.get("address", "").strip()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not full_name or not email or not phone_number or not password:
            messages.error(request, "Please fill in all required fields.")
            return redirect("register")

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Invalid email address.")
            return redirect("register")

        if not re.fullmatch(r"01[0125]\d{8}", phone_number):
            messages.error(request, "Invalid Egyptian phone number.")
            return redirect("register")

        if len(password) < 8:
            messages.error(request, "Password must be at least 8 characters.")
            return redirect("register")

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return redirect("register")

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists.")
            return redirect("register")

        if User.objects.filter(phone_number=phone_number).exists():
            messages.error(request, "Phone number already exists.")
            return redirect("register")

        user = User(
            full_name=full_name,
            email=email,
            phone_number=phone_number,
            address=address,
            role="Customer",
        )

        user.set_password(password)
        user.save()

        messages.success(request, "Account created successfully.")

        return redirect("login")

    return render(request, "accounts/register.html")


def login_view(request):

    if request.user.is_authenticated:

        if request.user.role == "Admin":
            return redirect("admin_dashboard")

        elif request.user.role == "Employee":
            return redirect("employee_dashboard")

        elif request.user.role == "Customer":
            return redirect("customer_cars")

    if request.method == "POST":

        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")

        user = authenticate(request, email=email, password=password)

        if user is not None:

            auth_login(request, user)

            if user.role == "Admin":
                return redirect("admin_dashboard")

            elif user.role == "Employee":
                return redirect("employee_dashboard")

            else:
                return redirect("customer_cars")

        messages.error(request, "Invalid Email or Password.")
        return redirect("login")

    return render(request, "accounts/login.html")


@require_POST
def logout_view(request):

    logout(request)

    messages.success(request, "You have been logged out successfully.")

    return redirect("home")


# ==========================================
# DASHBOARDS
# ==========================================


@role_required(["Admin"])
def admin_dashboard(request):
    from rental.analytics_views import get_admin_dashboard_context

    context = get_admin_dashboard_context(request)
    return render(request, "accounts/admin_dashboard.html", context)


@role_required(["Employee"])
def employee_dashboard(request):
    now = timezone.now()
    today = timezone.localdate()

    confirmed_qs = Reservation.objects.filter(status="Confirmed").select_related(
        "customer", "car", "pickup_office", "return_office"
    )
    active_qs = Reservation.objects.filter(status="In Progress").select_related(
        "customer", "car", "pickup_office", "return_office", "rental"
    )

    confirmed_count = confirmed_qs.count()
    pending_pickups_count = confirmed_qs.filter(pickup_date__lte=now).count()
    active_rentals_count = active_qs.count()
    pending_returns_count = active_qs.filter(return_date__date__lte=today).count()
    completed_rentals_count = Reservation.objects.filter(status="Completed").count()

    completed_payments_agg = Payment.objects.filter(
        payment_status="Completed"
    ).aggregate(total=Sum("amount"))
    payments_received_total = completed_payments_agg["total"] or Decimal("0.00")
    payments_received_count = Payment.objects.filter(payment_status="Completed").count()

    todays_pickups = confirmed_qs.filter(pickup_date__date__lte=today).order_by("pickup_date")[:8]
    active_rentals = active_qs.order_by("return_date")[:8]
    expected_returns = active_qs.filter(return_date__date=today).order_by("return_date")[:8]
    recent_returns = (
        Rental.objects.filter(actual_return_date__isnull=False)
        .select_related("reservation", "reservation__customer", "reservation__car", "return_employee")
        .order_by("-actual_return_date")[:8]
    )

    context = {
        "confirmed_count": confirmed_count,
        "pending_pickups_count": pending_pickups_count,
        "active_rentals_count": active_rentals_count,
        "pending_returns_count": pending_returns_count,
        "completed_rentals_count": completed_rentals_count,
        "payments_received_total": payments_received_total,
        "payments_received_count": payments_received_count,
        "todays_pickups": todays_pickups,
        "active_rentals": active_rentals,
        "expected_returns": expected_returns,
        "recent_returns": recent_returns,
    }

    return render(request, "accounts/employee_dashboard.html", context)

@role_required(["Admin"])
def manage_employees(request):

    employees = User.objects.filter(role="Employee").order_by("full_name")

    return render(request, "accounts/manage_employees.html", {"employees": employees})


@role_required(["Admin"])
@require_POST
def add_employee(request):

    full_name = request.POST.get("full_name", "").strip()
    email = request.POST.get("email", "").strip().lower()
    phone_number = request.POST.get("phone_number", "").strip()
    address = request.POST.get("address", "").strip()
    password = request.POST.get("password", "")

    if not full_name or not email or not phone_number or not password:
        messages.error(request, "Please fill in all required fields.")
        return redirect("manage_employees")

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Invalid email address.")
        return redirect("manage_employees")

    if not re.fullmatch(r"01[0125]\d{8}", phone_number):
        messages.error(request, "Invalid Egyptian phone number.")
        return redirect("manage_employees")

    if len(password) < 8:
        messages.error(request, "Password must be at least 8 characters.")
        return redirect("manage_employees")

    if User.objects.filter(email=email).exists():
        messages.error(request, "Email already exists.")
        return redirect("manage_employees")

    if User.objects.filter(phone_number=phone_number).exists():
        messages.error(request, "Phone number already exists.")
        return redirect("manage_employees")

    employee = User(
        full_name=full_name,
        email=email,
        phone_number=phone_number,
        address=address,
        role="Employee",
    )

    employee.set_password(password)
    employee.save()

    messages.success(request, "Employee created successfully.")

    return redirect("manage_employees")


@role_required(["Admin"])
@require_POST
def toggle_employee_status(request, user_id):

    employee = get_object_or_404(User, user_id=user_id, role="Employee")

    employee.is_active = not employee.is_active

    employee.save(update_fields=["is_active"])

    if employee.is_active:
        messages.success(request, "Employee account activated successfully.")
    else:
        messages.success(request, "Employee account deactivated successfully.")

    return redirect("manage_employees")


@role_required(["Admin"])
@require_POST
def delete_employee(request, user_id):

    employee = get_object_or_404(User, user_id=user_id, role="Employee")

    rental_exists = (
        Rental.objects.filter(pickup_employee_id=user_id).exists()
        or Rental.objects.filter(return_employee_id=user_id).exists()
    )

    if rental_exists:

        messages.error(
            request,
            "Cannot delete this employee because they are linked to rental records. Disable the account instead.",
        )

    else:

        employee.delete()

        messages.success(request, "Employee deleted successfully.")

    return redirect("manage_employees")


# ==========================================
# CUSTOMER MANAGEMENT
# ==========================================


@role_required(["Admin"])
def manage_customers(request):

    search_query = request.GET.get("search", "").strip()

    customers = User.objects.filter(role="Customer")

    if search_query:

        customers = customers.filter(
            Q(full_name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(phone_number__icontains=search_query)
        )

    customers = customers.order_by("full_name")

    context = {"customers": customers, "search_query": search_query}

    return render(request, "accounts/manage_customers.html", context)


@role_required(["Admin"])
@require_POST
def toggle_customer_status(request, user_id):

    customer = get_object_or_404(User, user_id=user_id, role="Customer")

    customer.is_active = not customer.is_active

    customer.save(update_fields=["is_active"])

    if customer.is_active:
        messages.success(request, "Customer account activated successfully.")
    else:
        messages.success(request, "Customer account deactivated successfully.")

    return redirect("manage_customers")


# ==========================================
# CUSTOMER PROFILE
# ==========================================


@role_required(["Customer"])
def customer_profile(request):

    customer = request.user

    return render(request, "accounts/customer_profile.html", {"customer": customer})


@role_required(["Customer"])
@require_POST
def update_customer_profile(request):

    customer = request.user

    full_name = request.POST.get("full_name", "").strip()
    email = request.POST.get("email", "").strip().lower()
    phone_number = request.POST.get("phone_number", "").strip()
    address = request.POST.get("address", "").strip()

    if not full_name or not email or not phone_number:
        messages.error(request, "Please fill in all required fields.")
        return redirect("customer_profile")

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Invalid email address.")
        return redirect("customer_profile")

    if not re.fullmatch(r"01[0125]\d{8}", phone_number):
        messages.error(request, "Invalid Egyptian phone number.")
        return redirect("customer_profile")

    if User.objects.filter(email=email).exclude(user_id=customer.user_id).exists():

        messages.error(request, "Email already exists.")
        return redirect("customer_profile")

    if (
        User.objects.filter(phone_number=phone_number)
        .exclude(user_id=customer.user_id)
        .exists()
    ):

        messages.error(request, "Phone number already exists.")
        return redirect("customer_profile")

    customer.full_name = full_name
    customer.email = email
    customer.phone_number = phone_number
    customer.address = address

    customer.save(update_fields=["full_name", "email", "phone_number", "address"])

    messages.success(request, "Profile updated successfully.")

    return redirect("customer_profile")


# ==========================================
# EMPLOYEE PROFILE
# ==========================================


@role_required(["Employee"])
def employee_profile(request):

    employee = request.user

    return render(request, "accounts/employee_profile.html", {"employee": employee})


@role_required(["Employee"])
@require_POST
def update_employee_profile(request):

    employee = request.user

    full_name = request.POST.get("full_name", "").strip()
    email = request.POST.get("email", "").strip().lower()
    phone_number = request.POST.get("phone_number", "").strip()
    address = request.POST.get("address", "").strip()

    if not full_name or not email or not phone_number:
        messages.error(request, "Please fill in all required fields.")
        return redirect("employee_profile")

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Invalid email address.")
        return redirect("employee_profile")

    if not re.fullmatch(r"01[0125]\d{8}", phone_number):
        messages.error(request, "Invalid Egyptian phone number.")
        return redirect("employee_profile")

    if User.objects.filter(email=email).exclude(user_id=employee.user_id).exists():

        messages.error(request, "Email already exists.")
        return redirect("employee_profile")

    if (
        User.objects.filter(phone_number=phone_number)
        .exclude(user_id=employee.user_id)
        .exists()
    ):

        messages.error(request, "Phone number already exists.")
        return redirect("employee_profile")

    employee.full_name = full_name
    employee.email = email
    employee.phone_number = phone_number
    employee.address = address

    employee.save(update_fields=["full_name", "email", "phone_number", "address"])

    messages.success(request, "Profile updated successfully.")

    return redirect("employee_profile")


# ==========================================
# ADMIN PROFILE
# ==========================================


@role_required(["Admin"])
def admin_profile(request):

    admin = request.user

    return render(request, "accounts/admin_profile.html", {"admin": admin})


@role_required(["Admin"])
@require_POST
def update_admin_profile(request):

    admin = request.user

    full_name = request.POST.get("full_name", "").strip()
    email = request.POST.get("email", "").strip().lower()
    phone_number = request.POST.get("phone_number", "").strip()
    address = request.POST.get("address", "").strip()

    if not full_name or not email or not phone_number:
        messages.error(request, "Please fill in all required fields.")
        return redirect("admin_profile")

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Invalid email address.")
        return redirect("admin_profile")

    if not re.fullmatch(r"01[0125]\d{8}", phone_number):
        messages.error(request, "Invalid Egyptian phone number.")
        return redirect("admin_profile")

    if User.objects.filter(email=email).exclude(user_id=admin.user_id).exists():

        messages.error(request, "Email already exists.")
        return redirect("admin_profile")

    if (
        User.objects.filter(phone_number=phone_number)
        .exclude(user_id=admin.user_id)
        .exists()
    ):

        messages.error(request, "Phone number already exists.")
        return redirect("admin_profile")

    admin.full_name = full_name
    admin.email = email
    admin.phone_number = phone_number
    admin.address = address

    admin.save(update_fields=["full_name", "email", "phone_number", "address"])

    messages.success(request, "Profile updated successfully.")

    return redirect("admin_profile")


# ==========================================
# CHANGE PASSWORD
# ==========================================


@role_required(["Admin", "Employee", "Customer"])
def change_password(request):

    return render(request, "accounts/change_password.html")


@role_required(["Admin", "Employee", "Customer"])
@require_POST
def update_password(request):

    user = request.user

    current_password = request.POST.get("current_password", "")
    new_password = request.POST.get("new_password", "")
    confirm_password = request.POST.get("confirm_password", "")

    if not user.check_password(current_password):

        messages.error(request, "Current password is incorrect.")
        return redirect("change_password")

    if len(new_password) < 8:

        messages.error(request, "New password must be at least 8 characters.")
        return redirect("change_password")

    if new_password != confirm_password:

        messages.error(request, "New passwords do not match.")
        return redirect("change_password")

    if current_password == new_password:

        messages.error(request, "New password must be different from current password.")
        return redirect("change_password")

    user.set_password(new_password)

    user.save(update_fields=["password"])

    update_session_auth_hash(request, user)

    messages.success(request, "Password changed successfully.")

    return redirect("change_password")
