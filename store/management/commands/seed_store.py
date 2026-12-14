"""Management command to populate the sample e-commerce database with realistic data."""

import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from faker import Faker

from store.models import Category, Customer, Order, OrderItem, Product

COUNTRIES = [
    "United States",
    "United Kingdom",
    "Canada",
    "Germany",
    "India",
    "Australia",
    "France",
    "Japan",
]

CATALOG = {
    "Electronics": [
        ("Wireless Noise-Cancelling Headphones", Decimal("249.99")),
        ("Mechanical Keyboard", Decimal("129.00")),
        ("27-inch 4K Monitor", Decimal("399.50")),
        ("USB-C Docking Station", Decimal("89.99")),
        ("Ergonomic Wireless Mouse", Decimal("64.50")),
        ("Portable SSD 1TB", Decimal("109.00")),
    ],
    "Home & Kitchen": [
        ("Espresso Coffee Machine", Decimal("320.00")),
        ("Air Fryer XL", Decimal("119.99")),
        ("Cast Iron Skillet", Decimal("49.50")),
        ("Stainless Steel Kettle", Decimal("39.99")),
        ("Smart Air Purifier", Decimal("189.00")),
    ],
    "Books": [
        ("Designing Data-Intensive Applications", Decimal("45.00")),
        ("Fluent Python", Decimal("54.99")),
        ("Two Scoops of Django", Decimal("49.95")),
        ("Clean Architecture", Decimal("38.00")),
        ("System Design Interview", Decimal("36.50")),
    ],
    "Fitness": [
        ("Adjustable Dumbbell Set", Decimal("210.00")),
        ("Yoga Mat Pro", Decimal("42.00")),
        ("Running Shoes", Decimal("135.00")),
        ("Smart Fitness Watch", Decimal("199.00")),
        ("Resistance Bands Kit", Decimal("24.99")),
    ],
    "Office": [
        ("Standing Desk Converter", Decimal("175.00")),
        ("Ergonomic Office Chair", Decimal("340.00")),
        ("LED Desk Lamp", Decimal("44.00")),
        ("Laptop Aluminum Stand", Decimal("35.00")),
        ("Noise-Reducing Desk Mat", Decimal("28.50")),
    ],
    "Apparel": [
        ("Merino Wool Hoodie", Decimal("95.00")),
        ("Waterproof Rain Jacket", Decimal("140.00")),
        ("Cotton Crewneck T-Shirt", Decimal("22.00")),
        ("Everyday Chino Pants", Decimal("68.00")),
        ("Canvas Backpack", Decimal("79.00")),
    ],
}


class Command(BaseCommand):
    help = "Seed the store app with deterministic, realistic e-commerce data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--orders",
            type=int,
            default=1000,
            help="Number of orders to create (default: 1000).",
        )
        parser.add_argument(
            "--customers",
            type=int,
            default=150,
            help="Number of customers to create (default: 150).",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing store records before seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        num_orders = options["orders"]
        num_customers = options["customers"]

        if options["reset"]:
            OrderItem.objects.all().delete()
            Order.objects.all().delete()
            Product.objects.all().delete()
            Category.objects.all().delete()
            Customer.objects.all().delete()
            self.stdout.write("Cleared existing store data.")

        if Customer.objects.exists():
            self.stdout.write(
                self.style.WARNING(
                    "Store already has data. Run with --reset to wipe and re-seed."
                )
            )
            return

        # Fixed seeds so every run produces the same reproducible dataset
        fake = Faker()
        Faker.seed(42)
        rng = random.Random(42)

        # 1. Create categories and products
        products: list[Product] = []
        for category_name, items in CATALOG.items():
            category = Category.objects.create(name=category_name)
            for product_name, price in items:
                products.append(
                    Product(
                        name=product_name,
                        category=category,
                        price=price,
                        stock_quantity=rng.randint(5, 250),
                    )
                )
        Product.objects.bulk_create(products)
        products = list(Product.objects.all())

        # 2. Create customers with signup dates spanning 2024-01-01 to 2026-09-30
        base_signup = datetime(2024, 1, 1, tzinfo=timezone.utc)
        customers: list[Customer] = []
        seen_emails: set[str] = set()
        for idx in range(num_customers):
            name = fake.name()
            email = f"{name.lower().replace(' ', '.').replace("'", '')}.{idx}@example.com"
            while email in seen_emails:
                email = f"user{idx}.{rng.randint(100, 999)}@example.com"
            seen_emails.add(email)
            signup_dt = base_signup + timedelta(days=rng.randint(0, 980))
            customers.append(
                Customer(
                    name=name,
                    email=email,
                    country=rng.choices(
                        COUNTRIES, weights=[30, 15, 12, 10, 12, 8, 7, 6], k=1
                    )[0],
                    signup_date=signup_dt.date(),
                )
            )
        Customer.objects.bulk_create(customers)
        customers = list(Customer.objects.all())

        # 3. Create orders and line items across 2024-01-15 to 2026-12-01
        statuses = [
            Order.Status.COMPLETED,
            Order.Status.PENDING,
            Order.Status.CANCELLED,
            Order.Status.REFUNDED,
        ]
        status_weights = [76, 10, 8, 6]

        orders_to_create: list[Order] = []
        order_items_spec: list[list[tuple[Product, int]]] = []
        end_date = datetime(2026, 12, 1, tzinfo=timezone.utc)

        for _ in range(num_orders):
            customer = rng.choice(customers)
            earliest = datetime.combine(
                customer.signup_date, datetime.min.time(), tzinfo=timezone.utc
            )
            span_days = max(1, (end_date - earliest).days)
            created_at = earliest + timedelta(
                days=rng.randint(0, span_days),
                hours=rng.randint(0, 23),
                minutes=rng.randint(0, 59),
            )

            chosen_products = rng.sample(products, k=rng.randint(1, 4))
            spec = [(prod, rng.randint(1, 3)) for prod in chosen_products]
            total = sum((prod.price * qty for prod, qty in spec), Decimal("0.00"))

            orders_to_create.append(
                Order(
                    customer=customer,
                    status=rng.choices(statuses, weights=status_weights, k=1)[0],
                    total_amount=total,
                    created_at=created_at,
                )
            )
            order_items_spec.append(spec)

        created_orders = Order.objects.bulk_create(orders_to_create)

        order_items: list[OrderItem] = []
        for order, spec in zip(created_orders, order_items_spec):
            for prod, qty in spec:
                order_items.append(
                    OrderItem(
                        order=order,
                        product=prod,
                        quantity=qty,
                        unit_price=prod.price,
                    )
                )
        OrderItem.objects.bulk_create(order_items)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Category.objects.count()} categories, "
                f"{Product.objects.count()} products, "
                f"{Customer.objects.count()} customers, "
                f"{Order.objects.count()} orders, and "
                f"{OrderItem.objects.count()} order items."
            )
        )
