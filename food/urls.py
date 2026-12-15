from django.urls import path
from . import views

urlpatterns = [
    # Core & Authentication
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('api/otp/send/', views.send_registration_otp, name='send_registration_otp'),
    path('api/otp/verify/', views.verify_registration_otp, name='verify_registration_otp'),
    path('verify-otp/', views.verify_otp, name='verify_otp'),
    path('resend-otp/', views.resend_otp, name='resend_otp'),
    path('login/', views.customer_login, name='login'),
    path('logout/', views.customer_logout, name='logout'),
    path('profile/', views.customer_profile, name='profile'),

    # Real-Time Socket.IO & Notifications API
    path('api/socket-token/', views.api_socket_token, name='api_socket_token'),
    path('api/notifications/', views.api_notifications, name='api_notifications'),
    path('api/notifications/mark-read/', views.api_notifications_mark_read, name='api_notifications_mark_read'),

    # Live Location & Geocoding APIs
    path('api/location/reverse-geocode/', views.api_reverse_geocode, name='api_reverse_geocode'),
    path('api/location/search/', views.api_search_location, name='api_search_location'),
    path('api/location/save/', views.api_save_customer_location, name='api_save_customer_location'),
    path('api/delivery/location/<int:order_id>/', views.api_delivery_location_update, name='api_delivery_location_update'),

    # Shopping Cart
    path('cart/', views.cart_view, name='cart'),
    path('cart/add/<int:food_id>/', views.cart_add, name='cart_add'),
    path('cart/update/<int:food_id>/<str:action>/', views.cart_update, name='cart_update'),
    path('cart/clear/', views.cart_clear, name='cart_clear'),

    # Food Ordering & Tracking
    path('checkout/', views.checkout, name='checkout'),
    path('orders/confirmation/<str:order_number>/', views.order_confirmation, name='order_confirmation'),
    path('my-orders/', views.my_orders, name='my_orders'),
    path('orders/cancel/<str:order_number>/', views.cancel_order, name='cancel_order'),

    # Meal Subscription System
    path('subscriptions/', views.subscription_plans, name='subscriptions'),
    path('subscriptions/subscribe/<int:plan_id>/', views.subscribe_plan, name='subscribe_plan'),
    path('subscriptions/my/', views.my_subscriptions, name='my_subscriptions'),
    path('subscriptions/toggle/<str:subscription_number>/', views.toggle_subscription, name='toggle_subscription'),

    # Payments & Wallet Ledger
    path('payments/', views.payment_dashboard, name='payments'),
    path('payments/topup/', views.wallet_topup, name='wallet_topup'),
    path('payments/verify/', views.verify_razorpay_payment, name='verify_payment'),
    path('payments/failed/', views.razorpay_payment_failed, name='razorpay_payment_failed'),
    path('payments/retry/<str:order_number>/', views.retry_order_payment, name='retry_order_payment'),
    path('payments/settle-order/<str:order_number>/', views.settle_order_payment, name='settle_order_payment'),

    # Owner, Kitchen & Admin Management Portal
    path('owner/', views.admin_dashboard, name='admin_dashboard'),
    path('kitchen/', views.kitchen_dashboard, name='kitchen_dashboard'),
    path('owner/order/<int:order_id>/status/', views.admin_update_order_status, name='admin_update_order_status'),
    path('kitchen/order/<int:order_id>/status/', views.admin_update_order_status, name='kitchen_update_order_status'),
    path('owner/food/add/', views.admin_add_food_item, name='admin_add_food'),
    path('owner/food/<int:food_id>/toggle/', views.admin_toggle_food_availability, name='admin_toggle_food'),
    path('owner/food/<int:food_id>/price/', views.admin_update_food_price, name='admin_update_price'),
    path('owner/food/<int:food_id>/stock/', views.admin_update_food_stock, name='admin_update_stock'),

    # Customer Reviews & Ratings
    path('reviews/submit/', views.submit_review, name='submit_review'),
]
