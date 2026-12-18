CREATE DATABASE car_rental_system;

USE car_rental_system;


-- 1. Users
CREATE TABLE users (
    user_id INT PRIMARY KEY AUTO_INCREMENT,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    phone_number VARCHAR(11) NOT NULL UNIQUE,
    address VARCHAR(255),
    password VARCHAR(255) NOT NULL,
    last_login DATETIME(6) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    role ENUM('Admin', 'Employee', 'Customer')
        NOT NULL DEFAULT 'Customer'
);


-- 2. Offices
CREATE TABLE offices (
    office_id INT PRIMARY KEY AUTO_INCREMENT,
    office_name VARCHAR(100) NOT NULL,
    city VARCHAR(100) NOT NULL,
    address VARCHAR(255) NOT NULL,
    phone_number VARCHAR(11) NOT NULL UNIQUE
);


-- 3. Car Categories
CREATE TABLE car_categories (
    category_id INT PRIMARY KEY AUTO_INCREMENT,
    category_name VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255)
);


-- 4. Cars
CREATE TABLE cars (
    car_id INT PRIMARY KEY AUTO_INCREMENT,
    brand VARCHAR(50) NOT NULL,
    model VARCHAR(50) NOT NULL,
    year YEAR NOT NULL,
    color VARCHAR(30) NOT NULL,
    plate_number VARCHAR(20) NOT NULL UNIQUE,
    daily_rate DECIMAL(10, 2) NOT NULL CHECK (daily_rate > 0),

    status ENUM('Active', 'Out Of Service', 'Maintenance')
        NOT NULL DEFAULT 'Active',

    category_id INT NOT NULL,
    office_id INT NOT NULL,

    FOREIGN KEY (category_id) REFERENCES car_categories(category_id),
    FOREIGN KEY (office_id) REFERENCES offices(office_id)
);


-- 5. Reservations
CREATE TABLE reservations (
    reservation_id INT PRIMARY KEY AUTO_INCREMENT,
    customer_id INT NOT NULL,
    car_id INT NOT NULL,
    pickup_office_id INT NOT NULL,
    return_office_id INT NOT NULL,

    reservation_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    pickup_date DATETIME NOT NULL,
    return_date DATETIME NOT NULL,

    total_cost DECIMAL(10, 2) NOT NULL CHECK (total_cost > 0),

    status ENUM(
        'Pending',
        'Confirmed',
        'Cancelled',
        'In Progress',
        'Completed'
    ) NOT NULL DEFAULT 'Pending',

    CHECK (return_date > pickup_date),

    FOREIGN KEY (customer_id) REFERENCES users(user_id),
    FOREIGN KEY (car_id) REFERENCES cars(car_id),
    FOREIGN KEY (pickup_office_id) REFERENCES offices(office_id),
    FOREIGN KEY (return_office_id) REFERENCES offices(office_id)
);


-- 6. Payments
CREATE TABLE payments (
    payment_id INT PRIMARY KEY AUTO_INCREMENT,
    reservation_id INT NOT NULL,

    amount DECIMAL(10, 2) NOT NULL CHECK (amount > 0),

    payment_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    payment_method ENUM('Cash', 'Card', 'Online') NOT NULL,

    payment_status ENUM(
        'Pending',
        'Completed',
        'Failed',
        'Refunded'
    ) NOT NULL,

    FOREIGN KEY (reservation_id) REFERENCES reservations(reservation_id)
);


-- 7. Rental
CREATE TABLE rental (
    rental_id INT PRIMARY KEY AUTO_INCREMENT,
    reservation_id INT NOT NULL UNIQUE,

    actual_pickup_date DATETIME,
    actual_return_date DATETIME,

    pickup_employee_id INT,
    return_employee_id INT,

    return_condition VARCHAR(200),

    additional_charges DECIMAL(10, 2)
        NOT NULL DEFAULT 0 CHECK (additional_charges >= 0),

    CHECK (
        actual_return_date IS NULL
        OR actual_pickup_date IS NULL
        OR actual_return_date >= actual_pickup_date
    ),

    FOREIGN KEY (reservation_id) REFERENCES reservations(reservation_id),
    FOREIGN KEY (pickup_employee_id) REFERENCES users(user_id),
    FOREIGN KEY (return_employee_id) REFERENCES users(user_id)
);
-- Starter car categories
INSERT INTO car_categories (category_name) VALUES ('Economy'), ('Sedan'), ('SUV'), ('Luxury');
