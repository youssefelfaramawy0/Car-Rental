from decimal import Decimal
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from rental.models import Car, CarCategory, Office, Payment, Rental, Reservation


class AccountsAndPermissionsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@lux.com",
            password="Password123!",
            full_name="Admin User",
            phone_number="01000000001",
            role="Admin",
        )
        self.employee = User.objects.create_user(
            email="emp@lux.com",
            password="Password123!",
            full_name="Employee User",
            phone_number="01100000002",
            role="Employee",
        )
        self.customer = User.objects.create_user(
            email="cust@lux.com",
            password="Password123!",
            full_name="Customer User",
            phone_number="01200000003",
            role="Customer",
        )
        self.office1 = Office.objects.create(
            office_name="Cairo Downtown",
            city="Cairo",
            address="10 Tahrir St",
            phone_number="01011111111",
        )
        self.category = CarCategory.objects.create(category_name="Sedan", description="Executive")
        self.car = Car.objects.create(
            brand="Mercedes",
            model="E200",
            year=2025,
            color="Black",
            plate_number="ABC-100",
            daily_rate=Decimal("2500.00"),
            status="Active",
            category=self.category,
            office=self.office1,
        )

    def test_home_page_has_no_search_bar_and_popular_cars_most_reserved(self):
        car2 = Car.objects.create(
            brand="Toyota",
            model="Corolla",
            year=2025,
            color="White",
            plate_number="ABC-200",
            daily_rate=Decimal("1200.00"),
            status="Active",
            category=self.category,
            office=self.office1,
        )
        now = timezone.now()
        Reservation.objects.create(
            customer=self.customer,
            car=car2,
            pickup_office=self.office1,
            return_office=self.office1,
            pickup_date=now + timedelta(days=2),
            return_date=now + timedelta(days=4),
            total_cost=Decimal("2400.00"),
            status="Confirmed",
        )
        Reservation.objects.create(
            customer=self.customer,
            car=car2,
            pickup_office=self.office1,
            return_office=self.office1,
            pickup_date=now + timedelta(days=6),
            return_date=now + timedelta(days=8),
            total_cost=Decimal("2400.00"),
            status="Completed",
        )

        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'name="pickup_office"')
        self.assertNotContains(resp, 'name="return_office"')
        self.assertNotContains(resp, 'name="pickup_date"')
        self.assertNotContains(resp, 'name="return_date"')
        self.assertNotContains(resp, "Find Your Vehicle")
        popular = list(resp.context["popular_cars"])
        self.assertLessEqual(len(popular), 4)
        self.assertEqual(popular[0].car_id, car2.car_id)

    def test_registration_and_login(self):
        resp = self.client.post(
            reverse("register"),
            {
                "full_name": "New Customer",
                "email": "new@lux.com",
                "phone_number": "01500000009",
                "address": "Maadi",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
        )
        self.assertRedirects(resp, reverse("login"))
        self.assertTrue(User.objects.filter(email="new@lux.com", role="Customer").exists())

        login_resp = self.client.post(
            reverse("login"),
            {"email": "new@lux.com", "password": "Password123!"},
        )
        self.assertRedirects(login_resp, reverse("customer_cars"))

    def test_profile_update_and_password_change_all_roles(self):
        for user, profile_url, update_url, new_phone in [
            (self.customer, "customer_profile", "update_customer_profile", "01200000091"),
            (self.employee, "employee_profile", "update_employee_profile", "01100000092"),
            (self.admin, "admin_profile", "update_admin_profile", "01000000093"),
        ]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse(profile_url)).status_code, 200)
            resp = self.client.post(
                reverse(update_url),
                {
                    "full_name": f"{user.full_name} Updated",
                    "email": user.email,
                    "phone_number": new_phone,
                    "address": "New Cairo",
                },
            )
            self.assertRedirects(resp, reverse(profile_url))
            user.refresh_from_db()
            self.assertEqual(user.phone_number, new_phone)

            pwd_resp = self.client.post(
                reverse("update_password"),
                {
                    "current_password": "Password123!",
                    "new_password": "NewPassword456!",
                    "confirm_password": "NewPassword456!",
                },
            )
            self.assertRedirects(pwd_resp, reverse("change_password"))
            user.refresh_from_db()
            self.assertTrue(user.check_password("NewPassword456!"))

    def test_role_permissions_matrix_direct_urls(self):
        # Customer forbidden from Admin/Employee endpoints
        self.client.force_login(self.customer)
        for url_name in [
            "admin_dashboard",
            "employee_dashboard",
            "manage_cars",
            "manage_offices",
            "manage_customers",
            "manage_employees",
            "manage_reservations",
            "manage_payments",
            "employee_rentals",
            "find_reservation",
            "employee_payments",
            "financial_analytics",
            "reservation_analytics",
            "fleet_analytics",
            "customer_analytics",
            "office_analytics",
            "admin_reports",
        ]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 403, f"Customer allowed on {url_name}")

        # Employee forbidden from Customer booking & Admin endpoints
        self.client.force_login(self.employee)
        for url_name in [
            "customer_cars",
            "customer_cars",
            "my_reservations",
            "my_payments",
            "admin_dashboard",
            "manage_cars",
            "manage_offices",
            "manage_customers",
            "manage_employees",
            "manage_reservations",
            "manage_payments",
            "financial_analytics",
            "admin_reports",
        ]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 403, f"Employee allowed on {url_name}")

        # Admin allowed on Customer + Admin endpoints, forbidden on Employee operational endpoints
        self.client.force_login(self.admin)
        for url_name in [
            "admin_dashboard",
            "customer_cars",
            "customer_cars",
            "my_reservations",
            "my_payments",
            "manage_cars",
            "manage_offices",
            "manage_customers",
            "manage_employees",
            "manage_reservations",
            "manage_payments",
            "financial_analytics",
            "reservation_analytics",
            "fleet_analytics",
            "customer_analytics",
            "office_analytics",
            "admin_reports",
        ]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 200, f"Admin blocked on {url_name}")

        for url_name in ["employee_dashboard", "employee_rentals", "find_reservation", "employee_payments"]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 403, f"Admin allowed on {url_name}")
