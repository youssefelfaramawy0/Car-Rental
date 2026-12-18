from django.urls import path
from . import views

urlpatterns = [
    # =========================
    # AUTHENTICATION
    # =========================
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    # =========================
    # DASHBOARDS
    # =========================
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("employee-dashboard/", views.employee_dashboard, name="employee_dashboard"),
    # =========================
    # EMPLOYEE MANAGEMENT
    # =========================
    path("manage-employees/", views.manage_employees, name="manage_employees"),
    path("add-employee/", views.add_employee, name="add_employee"),
    path(
        "toggle-employee/<int:user_id>/",
        views.toggle_employee_status,
        name="toggle_employee_status",
    ),
    path(
        "delete-employee/<int:user_id>/",
        views.delete_employee,
        name="delete_employee",
    ),
    # =========================
    # CUSTOMER MANAGEMENT
    # =========================
    path("manage-customers/", views.manage_customers, name="manage_customers"),
    path(
        "toggle-customer/<int:user_id>/",
        views.toggle_customer_status,
        name="toggle_customer_status",
    ),
    # =========================
    # USER PROFILES
    # =========================
    path("admin-profile/", views.admin_profile, name="admin_profile"),
    path("update-admin-profile/", views.update_admin_profile, name="update_admin_profile"),
    path("employee-profile/", views.employee_profile, name="employee_profile"),
    path("update-employee-profile/", views.update_employee_profile, name="update_employee_profile"),
    path("customer-profile/", views.customer_profile, name="customer_profile"),
    path("update-customer-profile/", views.update_customer_profile, name="update_customer_profile"),
    # =========================
    # CHANGE PASSWORD
    # =========================
    path("change-password/", views.change_password, name="change_password"),
    path("update-password/", views.update_password, name="update_password"),
    # =========================
    # HOME
    # =========================
    path("", views.home, name="home"),
]
