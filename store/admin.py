from django.contrib import admin

from store.models import Category, Customer, Order, OrderItem, Product

admin.site.register(Customer)
admin.site.register(Category)
admin.site.register(Product)
admin.site.register(Order)
admin.site.register(OrderItem)
