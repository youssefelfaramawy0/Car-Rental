# Car Rental System

Final project for Introduction to Database Systems, Faculty of Computer and Data Sciences, Alexandria National University.

Built with Django 6.1, MySQL, HTML, CSS and JavaScript.

## Features

- **Customers:** create an account, search cars, reserve, pay and follow their reservations and payments.
- **Employees:** confirm or cancel pending requests, hand over and receive cars, look up reservations by phone, record payments.
- **Admins:** manage cars, offices, customers, employees, reservations and payments, plus analytics.
- **Reports:** reservations within a period, car status on a day, reservations of a customer, daily payments.

## Setup

Requires Python 3.12+ and MySQL 8.

1. Install the packages:

   ```bash
   python -m venv venv
   venv\Scripts\activate        # macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create the database and tables. In the MySQL shell, as root:

   ```sql
   SOURCE DDl.sql;
   CREATE USER 'car_rental_user'@'localhost' IDENTIFIED BY 'choose-a-password';
   GRANT ALL PRIVILEGES ON car_rental_system.* TO 'car_rental_user'@'localhost';
   GRANT ALL PRIVILEGES ON test_car_rental_system.* TO 'car_rental_user'@'localhost';
   ```

3. Create `config/local_settings.py` (ignored by Git):

   ```python
   SECRET_KEY = "any-long-random-text"

   from .settings import DATABASES
   DATABASES["default"]["PASSWORD"] = "choose-a-password"
   ```

4. Create Django's own tables and the first admin:

   ```bash
   python manage.py migrate
   python manage.py shell -c "from accounts.models import User; User.objects.create_user('admin@example.com', 'ChangeMe123!', full_name='Admin', phone_number='01000000000', role='Admin')"
   ```

5. Run it and open http://127.0.0.1:8000:

   ```bash
   python manage.py runserver
   ```

Log in as the admin to add offices, cars and employees. Customers register from the sign-up page.

### Demo data (optional)

To fill an empty database with offices, 20 cars, customers, and reservations in every status with their payments, run this after step 2 (before step 4):

```sql
SOURCE database/seed.sql;
```

Then run `python manage.py migrate` and skip the admin creation command. All demo accounts use the password `Demo@12345`. Change it before any public deployment.

| Role | Email |
| --- | --- |
| Admin | admin@carrental.com |
| Employee | mona.adel@carrental.com |
| Customer | omar.hassan@example.com |

## Tests

```bash
python manage.py test
```

## Project structure

| Path | Contents |
| --- | --- |
| `accounts/` | users, login, registration, roles, static files |
| `rental/` | cars, offices, reservations, rentals, payments, reports |
| `templates/` | HTML pages |
| `config/` | Django settings and URLs |
| `DDl.sql` | database schema |
| `database/seed.sql` | demo data |
