from django.urls import path
from . import pending, views, analytics_views


urlpatterns = [
    path("pending/", pending.pending_requests, name="pending_requests"),

    # ========================================================
    # CAR MANAGEMENT - ADMIN
    # ========================================================

    path(
        "manage-cars/",
        views.manage_cars,
        name="manage_cars"
    ),

    path(
        "add-car/",
        views.add_car,
        name="add_car"
    ),

    path(
        "edit-car/<int:car_id>/",
        views.edit_car,
        name="edit_car"
    ),

    path(
        "delete-car/<int:car_id>/",
        views.delete_car,
        name="delete_car"
    ),

    path(
        "update-car-status/<int:car_id>/",
        views.update_car_status,
        name="update_car_status"
    ),


    # ========================================================
    # OFFICE MANAGEMENT - ADMIN
    # ========================================================

    path(
        "manage-offices/",
        views.manage_offices,
        name="manage_offices"
    ),

    path(
        "add-office/",
        views.add_office,
        name="add_office"
    ),

    path(
        "edit-office/<int:office_id>/",
        views.edit_office,
        name="edit_office"
    ),

    path(
        "delete-office/<int:office_id>/",
        views.delete_office,
        name="delete_office"
    ),


    # ========================================================
    # CUSTOMER CAR CATALOG
    # ========================================================

    path(
        "cars/",
        views.customer_cars,
        name="customer_cars"
    ),

    path(
        "car-details/<int:car_id>/",
        views.car_details,
        name="car_details"
    ),

    path(
        "create-reservation/<int:car_id>/",
        views.create_reservation,
        name="create_reservation"
    ),


    # ========================================================
    # CUSTOMER RESERVATIONS
    # ========================================================

    path(
        "my-reservations/",
        views.my_reservations,
        name="my_reservations"
    ),

    path(
        "reservation-details/<int:reservation_id>/",
        views.reservation_details,
        name="reservation_details"
    ),

    path(
        "cancel-reservation/<int:reservation_id>/",
        views.cancel_reservation,
        name="cancel_reservation"
    ),


    # ========================================================
    # ADMIN RESERVATION MANAGEMENT
    # ========================================================

    path(
        "manage-reservations/",
        views.manage_reservations,
        name="manage_reservations"
    ),

    path(
        "confirm-reservation/<int:reservation_id>/",
        views.confirm_reservation,
        name="confirm_reservation"
    ),

    path(
        "admin-cancel-reservation/<int:reservation_id>/",
        views.admin_cancel_reservation,
        name="admin_cancel_reservation"
    ),

    path(
        "staff-reservation-details/<int:reservation_id>/",
        views.staff_reservation_details,
        name="staff_reservation_details"
    ),


    # ========================================================
    # PAYMENT MANAGEMENT
    # ========================================================

    path(
        "record-payment/<int:reservation_id>/",
        views.record_payment,
        name="record_payment"
    ),

    path(
        "confirm-payment/<int:payment_id>/",
        views.confirm_payment,
        name="confirm_payment"
    ),

    path(
        "manage-payments/",
        views.manage_payments,
        name="manage_payments"
    ),

    path(
        "my-payments/",
        views.my_payments,
        name="my_payments"
    ),


    # ========================================================
    # RENTAL OPERATIONS - EMPLOYEE / ADMIN
    # ========================================================

    path(
        "employee-rentals/",
        views.employee_rentals,
        name="employee_rentals"
    ),

    path(
        "start-rental/<int:reservation_id>/",
        views.start_rental,
        name="start_rental"
    ),

    path(
        "return-rental/<int:reservation_id>/",
        views.return_rental,
        name="return_rental"
    ),

    path(
        "employee-payments/",
        views.employee_payments,
        name="employee_payments"
    ),

    path(
        "find-reservation/",
        views.find_reservation,
        name="find_reservation"
    ),

    # ========================================================
    # BUSINESS INTELLIGENCE ANALYTICS & REPORTS - ADMIN
    # ========================================================

    path(
        "analytics/financial/",
        analytics_views.financial_analytics,
        name="financial_analytics"
    ),

    path(
        "analytics/reservations/",
        analytics_views.reservation_analytics,
        name="reservation_analytics"
    ),

    path(
        "analytics/fleet/",
        analytics_views.fleet_analytics,
        name="fleet_analytics"
    ),

    path(
        "analytics/customers/",
        analytics_views.customer_analytics,
        name="customer_analytics"
    ),

    path(
        "analytics/offices/",
        analytics_views.office_analytics,
        name="office_analytics"
    ),

    path(
        "analytics/reports/",
        analytics_views.admin_reports,
        name="admin_reports"
    ),

]
