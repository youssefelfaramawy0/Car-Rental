from decimal import Decimal
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from rental.models import Car, CarCategory, Office, Payment, Rental, Reservation


class RentalWorkflowAndAnalyticsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@lux.com",
            password="Password123!",
            full_name="Admin Boss",
            phone_number="01010000001",
            role="Admin",
        )
        self.employee = User.objects.create_user(
            email="emp@lux.com",
            password="Password123!",
            full_name="Branch Staff",
            phone_number="01110000002",
            role="Employee",
        )
        self.customer = User.objects.create_user(
            email="cust@lux.com",
            password="Password123!",
            full_name="Omar Customer",
            phone_number="01210000003",
            address="Zamalek, Cairo",
            role="Customer",
        )
        self.office_a = Office.objects.create(
            office_name="Cairo Zamalek",
            city="Cairo",
            address="26th July Corridor",
            phone_number="01022222221",
        )
        self.office_b = Office.objects.create(
            office_name="Alexandria Corniche",
            city="Alexandria",
            address="Corniche Rd",
            phone_number="01022222222",
        )
        self.cat_suv = CarCategory.objects.create(category_name="SUV", description="Luxury SUV")
        self.car1 = Car.objects.create(
            brand="BMW",
            model="X5",
            year=2025,
            color="Black",
            plate_number="LUX-555",
            daily_rate=Decimal("3000.00"),
            status="Active",
            category=self.cat_suv,
            office=self.office_a,
        )
        self.car_maint = Car.objects.create(
            brand="Audi",
            model="Q7",
            year=2024,
            color="Grey",
            plate_number="LUX-777",
            daily_rate=Decimal("2800.00"),
            status="Maintenance",
            category=self.cat_suv,
            office=self.office_a,
        )

    def test_customer_booking_availability_payment_pickup_return(self):
        today = timezone.localdate()
        pickup_str = (today + timedelta(days=2)).strftime("%Y-%m-%d")
        return_str = (today + timedelta(days=5)).strftime("%Y-%m-%d")

        # 1. Customer creates reservation (3 days * 3000 = 9000)
        self.client.force_login(self.customer)
        create_page = self.client.get(reverse("create_reservation", args=[self.car1.car_id]))
        self.assertEqual(create_page.status_code, 200)
        self.assertContains(create_page, 'name="pickup_date"')
        self.assertContains(create_page, 'name="return_date"')

        resp = self.client.post(
            reverse("create_reservation", args=[self.car1.car_id]),
            {
                "pickup_office": self.office_a.office_id,
                "return_office": self.office_b.office_id,
                "pickup_date": pickup_str,
                "return_date": return_str,
            },
        )
        res = Reservation.objects.get(customer=self.customer)
        self.assertRedirects(resp, reverse("reservation_details", args=[res.reservation_id]))
        self.assertEqual(res.total_cost, Decimal("9000.00"))
        self.assertEqual(res.status, "Pending")

        # 2. Overlapping booking on same car should be blocked
        overlap_resp = self.client.post(
            reverse("create_reservation", args=[self.car1.car_id]),
            {
                "pickup_office": self.office_a.office_id,
                "return_office": self.office_a.office_id,
                "pickup_date": pickup_str,
                "return_date": return_str,
            },
        )
        self.assertRedirects(overlap_resp, reverse("car_details", args=[self.car1.car_id]))
        self.assertEqual(Reservation.objects.count(), 1)

        # 3. Customer submits partial Online payment (Pending)
        pay_resp = self.client.post(
            reverse("record_payment", args=[res.reservation_id]),
            {"payment_method": "Online", "amount": "4000.00"},
        )
        self.assertRedirects(pay_resp, reverse("reservation_details", args=[res.reservation_id]))
        online_payment = Payment.objects.get(reservation=res)
        self.assertEqual(online_payment.payment_status, "Pending")

        # 4. Employees can confirm pending requests
        self.client.force_login(self.employee)
        self.client.post(reverse("confirm_reservation", args=[res.reservation_id]))
        res.refresh_from_db()
        self.assertEqual(res.status, "Confirmed")

        # 5. Staff cannot book cars
        for staff in (self.employee, self.admin):
            self.client.force_login(staff)
            url = reverse("create_reservation", args=[self.car1.car_id])
            self.assertEqual(self.client.get(url).status_code, 403)

        # 6. Admin cannot start_rental or return_rental (403)
        self.assertEqual(
            self.client.post(reverse("start_rental", args=[res.reservation_id])).status_code,
            403,
        )

        # 7. Employee confirms online payment, records Cash payment, searches by phone, starts & returns rental
        self.client.force_login(self.employee)
        self.client.post(reverse("confirm_payment", args=[online_payment.payment_id]))
        online_payment.refresh_from_db()
        self.assertEqual(online_payment.payment_status, "Completed")

        self.client.post(
            reverse("record_payment", args=[res.reservation_id]),
            {"payment_method": "Cash", "amount": "5000.00"},
        )

        # Phone search tests
        bad_phone = self.client.get(reverse("find_reservation"), {"phone": "12345"})
        self.assertContains(bad_phone, "Invalid Egyptian phone number")
        no_match = self.client.get(reverse("find_reservation"), {"phone": "01099999999"})
        self.assertContains(no_match, "No customer found")
        found = self.client.get(reverse("find_reservation"), {"phone": self.customer.phone_number})
        self.assertEqual(found.status_code, 200)
        self.assertContains(found, self.customer.full_name)
        self.assertContains(found, f"#{res.reservation_id}")

        # Adjust pickup_date to past so pickup can start
        res.pickup_date = timezone.now() - timedelta(hours=1)
        res.save(update_fields=["pickup_date"])

        self.client.post(reverse("start_rental", args=[res.reservation_id]))
        res.refresh_from_db()
        self.assertEqual(res.status, "In Progress")
        rental = Rental.objects.get(reservation=res)
        self.assertEqual(rental.pickup_employee_id, self.employee.user_id)

        # Return rental with additional charges; car moves to return_office (office_b)
        self.client.post(
            reverse("return_rental", args=[res.reservation_id]),
            {"return_condition": "Clean, minor scratch", "additional_charges": "250.00"},
        )
        res.refresh_from_db()
        rental.refresh_from_db()
        self.car1.refresh_from_db()
        self.assertEqual(res.status, "Completed")
        self.assertEqual(rental.return_employee_id, self.employee.user_id)
        self.assertEqual(rental.additional_charges, Decimal("250.00"))
        self.assertEqual(self.car1.office_id, self.office_b.office_id)

        # 8. Admin Analytics & Reports render with real DB metrics
        self.client.force_login(self.admin)
        dash = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.context["total_revenue"], Decimal("9000.00"))
        self.assertEqual(dash.context["outstanding_payments"], Decimal("250.00"))

        for report in ["reservations_period", "car_status_date", "customer_reservations", "daily_payments"]:
            r_resp = self.client.get(
                reverse("admin_reports"),
                {"report": report, "customer_id": self.customer.user_id},
            )
            self.assertEqual(r_resp.status_code, 200)

    def test_all_pages_render_and_browse_cars_filters(self):
        # Customer browse filters & dashboards
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("customer_cars")).status_code, 200)
        self.assertEqual(
            self.client.get(
                reverse("customer_cars"),
                {"q": "BMW", "category": self.cat_suv.category_id, "sort": "price_asc"},
            ).status_code,
            200,
        )
        self.assertContains(
            self.client.get(reverse("customer_cars"), {"availability": "unavailable"}),
            "Q7",
        )
        self.assertEqual(self.client.get(reverse("car_details", args=[self.car1.car_id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_reservations")).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_payments")).status_code, 200)

        # Employee pages
        self.client.force_login(self.employee)
        self.assertEqual(self.client.get(reverse("employee_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("employee_rentals")).status_code, 200)
        self.assertEqual(self.client.get(reverse("employee_payments")).status_code, 200)

        # Admin management pages
        self.client.force_login(self.admin)
        for url_name in [
            "manage_cars",
            "add_car",
            "manage_offices",
            "add_office",
            "manage_employees",
            "manage_customers",
            "manage_reservations",
            "manage_payments",
        ]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 200, url_name)
        self.assertEqual(self.client.get(reverse("edit_car", args=[self.car1.car_id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("edit_office", args=[self.office_a.office_id])).status_code, 200)
