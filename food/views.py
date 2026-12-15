import json
import time
import random
import uuid
import datetime
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.utils import timezone
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from django.http import JsonResponse
from .cart_service import get_cart_data, add_to_cart_service, update_cart_service
from .models import (
    Cart,
    CustomerProfile,
    FoodCategory,
    FoodItem,
    SubscriptionPlan,
    OTPVerification,
    CreditTransaction,
    Order,
    OrderItem,
    CustomerSubscription,
    MealUsage,
    Payment,
    CustomerReview,
    Notification,
)
from .forms import (
    CustomerRegistrationForm,
    OTPVerificationForm,
    CustomerLoginForm,
    CustomerProfileUpdateForm,
    validate_coordinates,
)
from .sms_service import (
    normalize_phone_number,
    send_twilio_verify_otp,
    check_twilio_verify_otp,
)
from .realtime_service import (
    generate_socket_token,
    get_user_roles,
    serialize_notification,
    serialize_order_payload,
    notify_order_placed,
    notify_order_status_updated,
    notify_order_cancelled,
    notify_new_customer_registration,
    emit_stock_updated,
)
from .payment_service import (
    create_razorpay_order,
    verify_razorpay_signature,
    fetch_razorpay_payment_details,
    credit_customer_wallet,
    debit_customer_wallet,
    get_customer_payment_summary
)



# ==============================================================================
# 1. HOMEPAGE VIEW
# ==============================================================================
from django.db.models import Avg


def home(request):
    """
    Renders the modern FoodieHub – Taste of Madurai homepage.
    Passes categories, featured foods, active subscription plans, cart data,
    ratings statistics, and customer reviews from SQLite.
    """
    categories = FoodCategory.objects.all().order_by('display_order')
    # Always show ALL foods in menu regardless of low or zero stock
    featured_foods = FoodItem.objects.select_related('category').order_by('category__display_order', 'id')
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('duration_days')
    cart_data = get_cart_data(request)
    initial_cart_json = json.dumps([
        {
            'id': item['food_id'],
            'name': item['name'],
            'price': item['price'],
            'image': item['image_url'],
            'category': item['category'],
            'quantity': item['quantity'],
            'available_stock': item['available_stock'],
        }
        for item in cart_data.get('items', [])
    ])

    # Customer wallet balance
    wallet_balance = 0.00
    if request.user.is_authenticated:
        profile = getattr(request.user, 'customer_profile', None)
        if profile:
            wallet_balance = profile.credit_balance

    # Reviews and Rating Statistics from SQLite
    reviews_qs = CustomerReview.objects.filter(is_approved=True).select_related('user', 'food_item').order_by('-created_at')
    total_reviews = reviews_qs.count()
    avg_rating_val = reviews_qs.aggregate(Avg('rating'))['rating__avg']
    avg_rating = round(avg_rating_val, 1) if avg_rating_val else 5.0

    # Rating distribution (5★ to 1★)
    star_counts = {
        5: reviews_qs.filter(rating=5).count(),
        4: reviews_qs.filter(rating=4).count(),
        3: reviews_qs.filter(rating=3).count(),
        2: reviews_qs.filter(rating=2).count(),
        1: reviews_qs.filter(rating=1).count(),
    }
    star_percentages = {
        star: int((count / total_reviews * 100)) if total_reviews > 0 else 0
        for star, count in star_counts.items()
    }

    # Only customers who have ordered AND received food (status='Delivered') can review
    can_review = False
    has_delivered_orders = False
    user_ordered_dishes = []

    if request.user.is_authenticated:
        delivered_orders = Order.objects.filter(user=request.user, status='Delivered')
        if delivered_orders.exists():
            can_review = True
            has_delivered_orders = True
            # Get distinct dishes the customer received in delivered orders
            ordered_dish_ids = OrderItem.objects.filter(
                order__in=delivered_orders,
                food_item__isnull=False
            ).values_list('food_item_id', flat=True).distinct()
            user_ordered_dishes = FoodItem.objects.filter(id__in=ordered_dish_ids)

    context = {
        'categories': categories,
        'foods': featured_foods,
        'plans': plans,
        'cart': cart_data,
        'initial_cart_json': initial_cart_json,
        'wallet_balance': wallet_balance,
        'reviews': reviews_qs,
        'total_reviews': total_reviews,
        'avg_rating': avg_rating,
        'avg_rating_int': int(avg_rating),
        'star_counts': star_counts,
        'star_percentages': star_percentages,
        'can_review': can_review,
        'has_delivered_orders': has_delivered_orders,
        'user_ordered_dishes': user_ordered_dishes,
    }
    return render(request, 'food/index.html', context)


@login_required(login_url='login')
def submit_review(request):
    """
    Submits a customer rating and review.
    Enforces authorization: Only customers who have ordered and received the food
    (order status='Delivered') are allowed to submit reviews.
    """
    if request.method != 'POST':
        return redirect('home')

    delivered_orders = Order.objects.filter(user=request.user, status='Delivered')
    if not delivered_orders.exists():
        messages.error(
            request,
            "Permission Denied: Only customers who have ordered and received their food from FoodieHub can submit a review."
        )
        return redirect('/#reviews')

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or '/#reviews'

    try:
        rating = int(request.POST.get('rating', 5))
        if rating < 1 or rating > 5:
            rating = 5
    except (ValueError, TypeError):
        rating = 5

    headline = request.POST.get('headline', '').strip()
    comment = request.POST.get('comment', '').strip()
    food_id = request.POST.get('food_item')

    if not comment:
        messages.error(request, "Please enter your review comments before submitting.")
        return redirect(next_url)

    food_item = None
    if food_id:
        food_item = FoodItem.objects.filter(id=food_id).first()

    order_id = request.POST.get('order_id')
    order_number = request.POST.get('order_number')
    specific_order = None
    if order_id:
        specific_order = delivered_orders.filter(id=order_id).first()
    elif order_number:
        specific_order = delivered_orders.filter(order_number=order_number).first()

    selected_order = specific_order or delivered_orders.latest('id')

    if not food_item and selected_order:
        first_item = selected_order.items.filter(food_item__isnull=False).first()
        if first_item:
            food_item = first_item.food_item

    CustomerReview.objects.create(
        user=request.user,
        food_item=food_item,
        order=selected_order,
        rating=rating,
        headline=headline or "Authentic Taste of Madurai",
        comment=comment,
        is_approved=True
    )

    messages.success(request, "Thank you! Your rating and review have been published successfully.")
    return redirect(next_url)



# ==============================================================================
# SHOPPING CART VIEWS (Server-Side Price Calculation)
# ==============================================================================
def cart_view(request):
    """
    Dedicated Cart review page showing selected items, images, quantities, subtotal, delivery charges, and final total.
    """
    cart_data = get_cart_data(request)
    for warn in cart_data.get('stock_warnings', []):
        messages.warning(request, warn)
    return render(request, 'food/cart.html', {'cart': cart_data})


def cart_add(request, food_id):
    """
    Adds a food item to the shopping cart after validating live stock.
    Accepts both AJAX (returns JSON) and standard POST/GET redirects.
    """
    qty = int(request.POST.get('quantity', 1)) if request.method == 'POST' else 1
    res = add_to_cart_service(request, food_id, quantity=qty)

    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('format') == 'json':
        cart_data = res.get('cart_data') or get_cart_data(request)
        serialized_items = [
            {
                'food_id': item['food_id'],
                'name': item['name'],
                'price': item['price'],
                'quantity': item['quantity'],
                'line_total': float(item['line_total']),
                'image_url': item['image_url'],
                'category': item['category'],
                'is_veg': item['is_veg'],
                'available_stock': item['available_stock'],
            }
            for item in cart_data.get('items', [])
        ]
        return JsonResponse({
            'success': res['success'],
            'message': res['message'],
            'available_stock': res.get('available_stock'),
            'cart_count': cart_data.get('total_quantity', 0),
            'subtotal': float(cart_data.get('subtotal', 0)),
            'delivery_fee': float(cart_data.get('delivery_fee', 0)),
            'total': float(cart_data.get('total', 0)),
            'items': serialized_items
        }, status=200 if res['success'] else 400)

    if res['success']:
        messages.success(request, res['message'])
    else:
        messages.error(request, res['message'])

    return redirect(request.POST.get('next') or request.META.get('HTTP_REFERER') or 'home')


def cart_update(request, food_id, action):
    """
    Updates quantity of an item in the cart: 'increase', 'decrease', or 'remove'.
    Enforces available stock limits.
    """
    cart_data, feedback, is_error = update_cart_service(request, food_id, action)

    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('format') == 'json':
        serialized_items = [
            {
                'food_id': item['food_id'],
                'name': item['name'],
                'price': item['price'],
                'quantity': item['quantity'],
                'line_total': float(item['line_total']),
                'image_url': item['image_url'],
                'category': item['category'],
                'is_veg': item['is_veg'],
                'available_stock': item['available_stock'],
            }
            for item in cart_data.get('items', [])
        ]
        return JsonResponse({
            'success': not is_error,
            'message': feedback or 'Cart updated.',
            'cart_count': cart_data['total_quantity'],
            'subtotal': float(cart_data['subtotal']),
            'delivery_fee': float(cart_data['delivery_fee']),
            'total': float(cart_data['total']),
            'items': serialized_items
        }, status=200 if not is_error else 400)

    if feedback:
        if is_error:
            messages.error(request, feedback)
        else:
            messages.info(request, feedback)

    return redirect('cart')


def cart_clear(request):
    """
    Clears all items from the cart.
    """
    request.session['cart'] = {}
    request.session.modified = True
    messages.info(request, "Your shopping cart has been cleared.")
    return redirect('cart')


# ==============================================================================
# FOOD ORDERING & CHECKOUT SYSTEM
# ==============================================================================
def generate_order_number():
    """Generates unique order number e.g. FH-1002"""
    while True:
        num = f"FH-{random.randint(1001, 9999)}"
        if not Order.objects.filter(order_number=num).exists():
            return num


@login_required(login_url='login')
def checkout(request):
    """
    Complete Checkout Process:
    1. Confirms customer delivery address & pinned Leaflet map doorstep.
    2. Allows selection between Home Delivery and Kitchen Pickup.
    3. Handles payment modes: Daily Payment, Subscription Meal Deduction, Wallet Credit.
    4. Creates Order & OrderItems in SQLite, deducts credits/meals, and clears cart.
    """
    cart_data = get_cart_data(request)
    if not cart_data['items']:
        messages.warning(request, "Your shopping cart is empty. Please add delicious food before checkout.")
        return redirect('home')

    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'phone_number': f"User{request.user.id}",
            'address': 'Madurai',
            'city': 'Madurai'
        }
    )

    # Check for active subscription
    active_subscription = CustomerSubscription.objects.filter(
        user=request.user,
        status='active',
        remaining_meals__gt=0
    ).first()

    today_str = datetime.date.today().isoformat()

    if request.method == 'POST':
        fulfilment = request.POST.get('fulfilment', 'delivery')
        delivery_address = request.POST.get('delivery_address', profile.address).strip()
        delivery_city = request.POST.get('delivery_city', profile.city).strip()
        phone_number = request.POST.get('phone_number', profile.phone_number).strip()
        order_date_raw = request.POST.get('order_date', today_str)
        payment_mode = request.POST.get('payment_mode', 'daily')
        payment_method = request.POST.get('payment_method', 'cash')
        notes = request.POST.get('notes', '').strip()

        # Parse order date safely
        try:
            order_date = datetime.date.fromisoformat(order_date_raw)
        except (ValueError, TypeError):
            order_date = datetime.date.today()

        # Parse and validate coordinates on backend
        lat_raw = request.POST.get('delivery_latitude') or profile.latitude
        lng_raw = request.POST.get('delivery_longitude') or profile.longitude
        has_confirmed_input = request.POST.get('location_confirmed', '').lower() in ('true', '1', 'on', 'yes')
        location_confirmed = has_confirmed_input or bool(profile.location_confirmed)

        if fulfilment == 'delivery':
            if not delivery_address:
                msg = "Please enter and confirm a delivery address for home delivery."
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'error': msg}, status=400)
                messages.error(request, msg)
                return redirect('checkout')
            if not location_confirmed:
                msg = "Please click 'Confirm Location' on the map before placing a Home Delivery order (or choose Kitchen Pickup)."
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'error': msg}, status=400)
                messages.error(request, msg)
                return redirect('checkout')

        try:
            lat, lng = validate_coordinates(lat_raw, lng_raw)
        except ValueError as coord_err:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': str(coord_err)}, status=400)
            messages.error(request, str(coord_err))
            return redirect('checkout')

        # Calculate final pricing based on fulfilment
        subtotal = cart_data['subtotal']
        if fulfilment == 'pickup':
            delivery_fee = Decimal('0.00')
        else:
            delivery_fee = cart_data['delivery_fee']
        total_amount = subtotal + delivery_fee

        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('format') == 'json'
        is_razorpay_order = (payment_mode == 'daily' and payment_method in ('online', 'razorpay'))

        # --- Validation & Deductions ---
        if payment_mode == 'subscription':
            if not active_subscription:
                msg = "You do not have an active meal subscription plan. Please select Daily payment."
                if is_ajax:
                    return JsonResponse({'success': False, 'error': msg}, status=400)
                messages.error(request, msg)
                return redirect('checkout')

            if MealUsage.objects.filter(subscription=active_subscription, date=order_date).exists():
                msg = (
                    f"You have already redeemed your subscription meal for {order_date}. "
                    "Each subscription covers 1 daily order. Please choose Daily Payment for additional orders."
                )
                if is_ajax:
                    return JsonResponse({'success': False, 'error': msg}, status=400)
                messages.error(request, msg)
                return redirect('checkout')

        elif payment_mode == 'credit':
            if profile.credit_balance < total_amount:
                msg = (
                    f"Insufficient wallet credit (Available: ₹{profile.credit_balance:.2f}, Required: ₹{total_amount:.2f}). "
                    "Please choose Cash on Delivery or Razorpay Online Payment."
                )
                if is_ajax:
                    return JsonResponse({'success': False, 'error': msg}, status=400)
                messages.error(request, msg)
                return redirect('checkout')

        try:
            updated_foods = []
            rzp_order_data = None

            with transaction.atomic():
                # Lock all ordered FoodItem rows in deterministic ID order to prevent overselling
                food_ids = sorted(item['food_id'] for item in cart_data['items'])
                locked_foods = {
                    f.id: f
                    for f in FoodItem.objects.select_for_update().filter(id__in=food_ids).order_by('id')
                }

                # Revalidate stock inside transaction before creating order or deducting balances
                for item in cart_data['items']:
                    locked_food = locked_foods.get(item['food_id'])
                    avail_stock = locked_food.available_stock if locked_food else 0
                    if avail_stock <= 0:
                        raise ValueError(f"Sorry, '{item['name']}' just went out of stock. Please update your cart.")
                    if item['quantity'] > avail_stock:
                        raise ValueError(
                            f"Insufficient stock for '{item['name']}': only {avail_stock} left, you requested {item['quantity']}."
                        )

                order_num = generate_order_number()

                # If Razorpay selected, create Razorpay order from backend BEFORE finalizing stock deduction
                if is_razorpay_order:
                    rzp_order_data = create_razorpay_order(
                        total_amount,
                        receipt_id=order_num,
                        notes={'order_number': order_num, 'user': request.user.username}
                    )
                    if not rzp_order_data.get('success'):
                        raise ValueError(rzp_order_data.get('error') or 'Unable to start Razorpay payment.')

                # Determine initial order status:
                # - Razorpay orders stay 'Pending' until backend verifies Razorpay signature
                # - Wallet / Subscription are immediately 'Order Confirmed'
                # - Cash on Delivery starts at 'Order Placed'
                if is_razorpay_order:
                    initial_status = 'Pending'
                elif payment_mode in ('subscription', 'credit'):
                    initial_status = 'Order Confirmed'
                else:
                    initial_status = 'Order Placed'

                order = Order.objects.create(
                    order_number=order_num,
                    user=request.user,
                    order_date=order_date,
                    fulfilment=fulfilment,
                    delivery_address=delivery_address if fulfilment == 'delivery' else 'Kitchen Self Pickup',
                    delivery_city=delivery_city,
                    delivery_latitude=lat,
                    delivery_longitude=lng,
                    location_confirmed=location_confirmed,
                    phone_number=phone_number,
                    payment_mode=payment_mode,
                    payment_method='razorpay' if is_razorpay_order else payment_method,
                    status=initial_status,
                    subtotal=subtotal,
                    delivery_fee=delivery_fee,
                    total_amount=total_amount,
                    notes=notes
                )

                # Also persist the confirmed delivery location to CustomerProfile so it stays saved across sessions
                if fulfilment == 'delivery' and delivery_address:
                    profile.address = delivery_address
                    if delivery_city:
                        profile.city = delivery_city
                    if lat is not None and lng is not None:
                        profile.latitude = lat
                        profile.longitude = lng
                    profile.location_confirmed = location_confirmed or profile.location_confirmed or (lat is not None and lng is not None)
                    profile.save(update_fields=['address', 'city', 'latitude', 'longitude', 'location_confirmed', 'updated_at'])

                # Save Order Items. NOTE: Do NOT deduct stock yet for Razorpay until signature is verified!
                for item in cart_data['items']:
                    locked_food = locked_foods[item['food_id']]
                    OrderItem.objects.create(
                        order=order,
                        food_item=locked_food,
                        food_name=locked_food.name,
                        unit_price=locked_food.price,
                        quantity=item['quantity'],
                        subtotal=item['line_total']
                    )
                    if not is_razorpay_order:
                        locked_food.stock_quantity = max(0, locked_food.stock_quantity - item['quantity'])
                        if locked_food.stock_quantity == 0:
                            locked_food.is_available = False
                        locked_food.save(update_fields=['stock_quantity', 'is_available', 'updated_at'])
                        updated_foods.append(locked_food)

                if is_razorpay_order:
                    Payment.objects.create(
                        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                        user=request.user,
                        order=order,
                        amount=total_amount,
                        payment_type='order',
                        payment_method='razorpay',
                        status='pending',
                        razorpay_order_id=rzp_order_data['order_id'],
                        transaction_reference=rzp_order_data['order_id'],
                    )
                    # Do NOT clear cart or notify kitchen yet; wait for verified payment!
                    return JsonResponse({
                        'success': True,
                        'razorpay_required': True,
                        'key_id': rzp_order_data['key_id'],
                        'razorpay_order_id': rzp_order_data['order_id'],
                        'amount_paise': rzp_order_data['amount_paise'],
                        'currency': rzp_order_data['currency'],
                        'order_number': order.order_number,
                        'customer_name': request.user.username,
                        'phone_number': phone_number,
                    })

                # Handle Subscription Deduction
                if payment_mode == 'subscription' and active_subscription:
                    active_subscription.remaining_meals -= 1
                    if active_subscription.remaining_meals == 0:
                        active_subscription.status = 'completed'
                    active_subscription.save()

                    MealUsage.objects.create(
                        subscription=active_subscription,
                        order=order,
                        date=order_date,
                        meals_deducted=1,
                        notes=f"Redeemed for Order #{order_num}"
                    )

                # Handle Wallet Deduction
                elif payment_mode == 'credit':
                    profile.credit_balance -= total_amount
                    profile.save()

                    CreditTransaction.objects.create(
                        transaction_id=f"TXN-{random.randint(1001, 9999)}",
                        user=request.user,
                        transaction_type='debit',
                        category='daily_order',
                        amount=total_amount,
                        balance_after=profile.credit_balance,
                        description=f"Payment for Order #{order_num}",
                        reference=order_num
                    )

                    Payment.objects.create(
                        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                        user=request.user,
                        order=order,
                        amount=total_amount,
                        payment_type='order',
                        payment_method='credit',
                        status='completed',
                        transaction_reference=order_num
                    )

                # Handle Cash on Delivery Payment Record
                else:
                    Payment.objects.create(
                        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                        user=request.user,
                        order=order,
                        amount=total_amount,
                        payment_type='order',
                        payment_method='cash',
                        status='pending',
                        transaction_reference='COD'
                    )

                # Clear cart
                request.session['cart'] = {}
                request.session.modified = True
                try:
                    Cart.objects.filter(user=request.user).delete()
                except Exception:
                    pass

            # Emit real-time Socket.IO & DB notifications after commit
            try:
                notify_order_placed(order)
                for f_obj in updated_foods:
                    emit_stock_updated(f_obj)
            except Exception:
                pass

            if is_ajax:
                return JsonResponse({
                    'success': True,
                    'razorpay_required': False,
                    'redirect_url': f"/orders/confirmation/{order_num}/"
                })

            messages.success(request, f"Order #{order_num} has been placed successfully!")
            return redirect('order_confirmation', order_number=order_num)

        except ValueError as stock_err:
            if is_ajax:
                return JsonResponse({'success': False, 'error': str(stock_err)}, status=400)
            messages.error(request, str(stock_err))
            return redirect('cart')
        except Exception as e:
            if is_ajax:
                return JsonResponse({'success': False, 'error': f"Failed to process order: {e}"}, status=500)
            messages.error(request, f"Failed to process order: {e}")
            return redirect('checkout')

    context = {
        'cart': cart_data,
        'profile': profile,
        'active_subscription': active_subscription,
        'wallet_balance': profile.credit_balance,
        'today': today_str,
    }
    return render(request, 'food/checkout.html', context)


@login_required(login_url='login')
def order_confirmation(request, order_number):
    """
    Displays order confirmation and real-time order tracking details.
    """
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    return render(request, 'food/order_confirmation.html', {'order': order})


@login_required(login_url='login')
def my_orders(request):
    """
    Displays the customer's full order history with active order tracking.
    """
    orders = Order.objects.filter(user=request.user).prefetch_related('items', 'payments', 'reviews').order_by('-created_at')
    return render(request, 'food/my_orders.html', {'orders': orders})


@login_required(login_url='login')
def cancel_order(request, order_number):
    """
    Allows customers to cancel an order if it has not entered Preparing or later.
    Automatically restores stock, refunds wallet credit, or restores subscription meal.
    """
    order = get_object_or_404(Order, order_number=order_number, user=request.user)

    if order.status not in ['Pending', 'Order Placed', 'Confirmed', 'Order Confirmed']:
        messages.error(request, f"Order #{order_number} cannot be cancelled as it is already '{order.display_status}'.")
        return redirect('my_orders')

    restored_foods = []
    with transaction.atomic():
        order.status = 'Cancelled'
        order.save()

        # Restore ordered stock quantities atomically
        for item in order.items.select_related('food_item'):
            if item.food_item:
                locked_food = FoodItem.objects.select_for_update().filter(id=item.food_item_id).first()
                if locked_food:
                    locked_food.stock_quantity += item.quantity
                    if locked_food.stock_quantity > 0:
                        locked_food.is_available = True
                    locked_food.save(update_fields=['stock_quantity', 'is_available', 'updated_at'])
                    restored_foods.append(locked_food)

        # Refund wallet credit if paid via credit
        if order.payment_mode == 'credit':
            profile = getattr(request.user, 'customer_profile', None)
            if profile:
                profile.credit_balance += order.total_amount
                profile.save()

                CreditTransaction.objects.create(
                    transaction_id=f"TXN-{random.randint(1001, 9999)}",
                    user=request.user,
                    transaction_type='credit',
                    category='refund',
                    amount=order.total_amount,
                    balance_after=profile.credit_balance,
                    description=f"Refund for cancelled Order #{order.order_number}",
                    reference=order.order_number
                )

        # Restore subscription meal if redeemed
        elif order.payment_mode == 'subscription':
            usage = MealUsage.objects.filter(order=order).first()
            if usage:
                sub = usage.subscription
                sub.remaining_meals += 1
                if sub.status == 'completed':
                    sub.status = 'active'
                sub.save()
                usage.delete()

    try:
        notify_order_cancelled(order, by_customer=True)
        for f_obj in restored_foods:
            emit_stock_updated(f_obj)
    except Exception:
        pass

    messages.info(request, f"Order #{order_number} has been cancelled and any credits, meals, or stock have been restored.")
    return redirect('my_orders')


# ==============================================================================
# MEAL SUBSCRIPTION SYSTEM
# ==============================================================================
def subscription_plans(request):
    """
    Displays all available meal subscription plans (One-Day, Weekly, Monthly)
    with plan prices, included meals, and features.
    """
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('duration_days')
    active_sub = None
    if request.user.is_authenticated:
        active_sub = CustomerSubscription.objects.filter(
            user=request.user,
            status='active',
            remaining_meals__gt=0
        ).first()

    return render(request, 'food/subscriptions.html', {
        'plans': plans,
        'active_sub': active_sub,
    })


@login_required(login_url='login')
def subscribe_plan(request, plan_id):
    """
    Allows customers to select a subscription plan, choose start date,
    confirm delivery address, and activate subscription with automatic expiry calculation.
    """
    plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={'phone_number': f"User{request.user.id}", 'address': 'Madurai', 'city': 'Madurai'}
    )

    today_str = datetime.date.today().isoformat()

    if request.method == 'POST':
        start_date_raw = request.POST.get('start_date', today_str)
        fulfilment = request.POST.get('fulfilment', 'delivery')
        delivery_address = request.POST.get('delivery_address', profile.address).strip()
        payment_method = request.POST.get('payment_method', 'cash')

        try:
            start_date = datetime.date.fromisoformat(start_date_raw)
        except (ValueError, TypeError):
            start_date = datetime.date.today()

        # Calculate subscription end date automatically: start_date + duration_days
        end_date = start_date + datetime.timedelta(days=plan.duration_days)

        # Generate unique subscription number e.g. SUB-1002
        while True:
            sub_num = f"SUB-{random.randint(1001, 9999)}"
            if not CustomerSubscription.objects.filter(subscription_number=sub_num).exists():
                break

        # Check wallet deduction if credit payment selected
        if payment_method == 'credit':
            if profile.credit_balance < plan.price:
                messages.error(
                    request,
                    f"Insufficient wallet balance (Available: ₹{profile.credit_balance:.2f}, Required: ₹{plan.price:.2f}). "
                    "Please select Cash on Delivery or Online Payment."
                )
                return render(request, 'food/subscribe.html', {
                    'plan': plan,
                    'profile': profile,
                    'today': today_str,
                    'wallet_balance': profile.credit_balance
                })

        try:
            with transaction.atomic():
                sub = CustomerSubscription.objects.create(
                    subscription_number=sub_num,
                    user=request.user,
                    plan=plan,
                    start_date=start_date,
                    end_date=end_date,
                    total_meals=plan.total_meals,
                    remaining_meals=plan.total_meals,
                    status='active',
                    fulfilment=fulfilment,
                    delivery_address=delivery_address if fulfilment == 'delivery' else 'Kitchen Pickup'
                )

                if payment_method == 'credit':
                    profile.credit_balance -= plan.price
                    profile.save()

                    CreditTransaction.objects.create(
                        transaction_id=f"TXN-{random.randint(1001, 9999)}",
                        user=request.user,
                        transaction_type='debit',
                        category='subscription',
                        amount=plan.price,
                        balance_after=profile.credit_balance,
                        description=f"Subscription activation: {plan.name}",
                        reference=sub_num
                    )

                    Payment.objects.create(
                        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                        user=request.user,
                        subscription=sub,
                        amount=plan.price,
                        payment_type='subscription',
                        payment_method='credit',
                        status='completed',
                        transaction_reference=sub_num
                    )
                else:
                    Payment.objects.create(
                        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                        user=request.user,
                        subscription=sub,
                        amount=plan.price,
                        payment_type='subscription',
                        payment_method=payment_method,
                        status='completed' if payment_method == 'online' else 'pending',
                        transaction_reference='ONLINE_SIMULATED' if payment_method == 'online' else 'COD'
                    )

            messages.success(
                request,
                f"Congratulations! Your {plan.name} is now active from {start_date} to {end_date}. "
                f"You have {plan.total_meals} meals ready to enjoy!"
            )
            return redirect('my_subscriptions')

        except Exception as e:
            messages.error(request, f"Failed to activate subscription: {e}")
            return redirect('subscriptions')

    return render(request, 'food/subscribe.html', {
        'plan': plan,
        'profile': profile,
        'today': today_str,
        'wallet_balance': profile.credit_balance
    })


@login_required(login_url='login')
def my_subscriptions(request):
    """
    Customer subscription dashboard:
    Displays active plans, remaining meals, daily meal usages, and expired subscription history.
    """
    active_subs = CustomerSubscription.objects.filter(
        user=request.user,
        status='active'
    ).order_by('-created_at')

    past_subs = CustomerSubscription.objects.filter(
        user=request.user
    ).exclude(status='active').order_by('-created_at')

    usages = MealUsage.objects.filter(
        subscription__user=request.user
    ).select_related('subscription', 'order').order_by('-date')[:10]

    return render(request, 'food/my_subscriptions.html', {
        'active_subs': active_subs,
        'past_subs': past_subs,
        'usages': usages,
    })


@login_required(login_url='login')
def toggle_subscription(request, subscription_number):
    """
    Allows customer to pause or resume an active subscription.
    """
    sub = get_object_or_404(CustomerSubscription, subscription_number=subscription_number, user=request.user)

    if sub.status == 'active':
        sub.status = 'paused'
        sub.save()
        messages.info(request, f"Subscription #{subscription_number} is now paused. You can resume anytime.")
    elif sub.status == 'paused':
        sub.status = 'active'
        sub.save()
        messages.success(request, f"Subscription #{subscription_number} has been resumed and is active!")
    else:
        messages.error(request, f"This subscription is '{sub.status}' and cannot be toggled.")

    return redirect('my_subscriptions')


# ==============================================================================
# 2. CUSTOMER REGISTRATION & TWILIO VERIFY OTP DISPATCH / VERIFICATION
# ==============================================================================
OTP_RESEND_COOLDOWN_SECONDS = 45
OTP_RATE_LIMIT_MAX_REQUESTS = 5
OTP_RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes


def _get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


@require_POST
def send_registration_otp(request):
    """
    AJAX Endpoint (CSRF-protected):
    1. Validates & normalizes Indian +91 mobile number.
    2. Checks mobile number is not already registered.
    3. Enforces cooldown (45s) & rate limit (5 requests / 15 min) against abuse.
    4. Dispatches a real SMS OTP via Twilio Verify API (never dummy/local OTP).
    5. Binds pending session_token & phone_number strictly to the server session & SQLite.
    """
    if request.user.is_authenticated:
        return JsonResponse({'success': False, 'error': 'You are already logged in.'}, status=400)

    raw_phone = request.POST.get('phone_number', '').strip()
    if not raw_phone and request.content_type == 'application/json':
        try:
            body = json.loads(request.body.decode('utf-8'))
            raw_phone = str(body.get('phone_number', '')).strip()
        except Exception:
            raw_phone = ''

    norm = normalize_phone_number(raw_phone, '+91')
    if not norm['is_valid']:
        return JsonResponse({
            'success': False,
            'error': 'Please enter a valid 10-digit Indian mobile number (must start with 6, 7, 8, or 9).'
        }, status=400)

    phone_national = norm['national']
    phone_e164 = norm['e164']

    if CustomerProfile.objects.filter(phone_number=phone_national).exists() or CustomerProfile.objects.filter(phone_number=phone_e164).exists():
        return JsonResponse({
            'success': False,
            'error': 'This mobile number is already registered. Please sign in instead.'
        }, status=400)

    # Server-side cooldown check (45s between OTP requests)
    pending = request.session.get('otp_pending') or {}
    now_ts = time.time()
    last_sent = float(pending.get('sent_at') or 0)
    elapsed = now_ts - last_sent
    if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
        retry_after = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) + 1
        return JsonResponse({
            'success': False,
            'error': f'Please wait {retry_after} seconds before requesting another OTP.',
            'retry_after': retry_after,
        }, status=429)

    # Server-side rate limiting per phone number and client IP
    ip = _get_client_ip(request)
    phone_rl_key = f"otp_rl_phone_{phone_national}"
    ip_rl_key = f"otp_rl_ip_{ip}"
    phone_hits = cache.get(phone_rl_key, 0)
    ip_hits = cache.get(ip_rl_key, 0)
    if phone_hits >= OTP_RATE_LIMIT_MAX_REQUESTS or ip_hits >= OTP_RATE_LIMIT_MAX_REQUESTS * 2:
        return JsonResponse({
            'success': False,
            'error': 'Too many OTP requests detected. Please wait 15 minutes before trying again.',
            'retry_after': 60,
        }, status=429)

    # Dispatch real SMS via Twilio Verify API
    twilio_res = send_twilio_verify_otp(phone_e164)
    if not twilio_res.get('success'):
        return JsonResponse({
            'success': False,
            'error': twilio_res.get('error') or 'Failed to dispatch SMS OTP via Twilio Verify.',
        }, status=400)

    # Increment rate limit counters only after accepted Twilio request
    cache.set(phone_rl_key, phone_hits + 1, OTP_RATE_LIMIT_WINDOW_SECONDS)
    cache.set(ip_rl_key, ip_hits + 1, OTP_RATE_LIMIT_WINDOW_SECONDS)

    # Invalidate any previously verified number in this session when a new OTP is requested
    request.session.pop('otp_verified', None)

    session_token = uuid.uuid4().hex
    expires_at = timezone.now() + datetime.timedelta(minutes=10)
    OTPVerification.objects.create(
        phone_number=phone_national,
        otp_code='',
        session_token=session_token,
        verify_sid=twilio_res.get('verify_sid') or '',
        is_verified=False,
        expires_at=expires_at,
    )

    request.session['otp_pending'] = {
        'phone': phone_national,
        'e164': phone_e164,
        'token': session_token,
        'sent_at': now_ts,
    }
    request.session.modified = True

    return JsonResponse({
        'success': True,
        'message': f"Verification OTP sent via SMS to {norm['masked']}.",
        'masked_phone': norm['masked'],
        'phone_national': phone_national,
        'phone_e164': phone_e164,
        'cooldown_seconds': OTP_RESEND_COOLDOWN_SECONDS,
    })


@require_POST
def verify_registration_otp(request):
    """
    AJAX Endpoint (CSRF-protected):
    Verifies the OTP strictly against Twilio Verify API and binds verification status
    to the exact phone number and session token on the server.
    """
    if request.user.is_authenticated:
        return JsonResponse({'success': False, 'verified': False, 'error': 'You are already logged in.'}, status=400)

    raw_phone = request.POST.get('phone_number', '').strip()
    otp_code = request.POST.get('otp_code', '').strip()
    if (not raw_phone or not otp_code) and request.content_type == 'application/json':
        try:
            body = json.loads(request.body.decode('utf-8'))
            raw_phone = str(body.get('phone_number', raw_phone)).strip()
            otp_code = str(body.get('otp_code', otp_code)).strip()
        except Exception:
            pass

    pending = request.session.get('otp_pending')
    if not pending:
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'No active OTP session found. Please enter your mobile number and click Send OTP.'
        }, status=400)

    norm = normalize_phone_number(raw_phone, '+91')
    if not norm['is_valid'] or norm['national'] != pending.get('phone'):
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'Mobile number changed after OTP was sent. Please request a new OTP for this number.'
        }, status=400)

    otp_record = OTPVerification.objects.filter(
        session_token=pending.get('token'),
        phone_number=pending.get('phone'),
    ).order_by('-created_at').first()

    if not otp_record:
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'OTP session not found. Please request a new OTP.'
        }, status=400)

    if otp_record.consumed_at is not None:
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'This verification session has already been used. Please request a new OTP.'
        }, status=400)

    if timezone.now() > otp_record.expires_at:
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'This OTP has expired. Please click Resend OTP to receive a fresh code.'
        }, status=400)

    if otp_record.attempts >= 5:
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': 'Too many incorrect OTP attempts. Please click Resend OTP to request a new code.'
        }, status=429)

    check_res = check_twilio_verify_otp(pending.get('e164'), otp_code)
    if not check_res.get('verified'):
        otp_record.attempts += 1
        otp_record.save(update_fields=['attempts'])
        return JsonResponse({
            'success': False,
            'verified': False,
            'error': check_res.get('error') or 'Incorrect OTP code. Please try again.'
        }, status=400)

    # Approved by Twilio Verify! Persist verification on server & session strictly for this phone + token
    otp_record.is_verified = True
    otp_record.save(update_fields=['is_verified'])

    request.session['otp_verified'] = {
        'phone': pending['phone'],
        'e164': pending['e164'],
        'token': pending['token'],
        'verified_at': time.time(),
    }
    request.session.modified = True

    return JsonResponse({
        'success': True,
        'verified': True,
        'phone_national': pending['phone'],
        'masked_phone': norm['masked'],
        'message': f"Mobile number {norm['masked']} verified successfully!"
    })


def register(request):
    """
    Customer Registration:
    - Validates username, password, phone, address, city, and map coordinates.
    - Blocks registration unless the submitted phone number has a genuine server-verified
      Twilio Verify OTP session bound to that exact phone number.
    - Saves CustomerProfile and redirects to existing Login system.
    """
    if request.user.is_authenticated:
        return redirect('home')

    verified_info = request.session.get('otp_verified') or {}
    verified_phone = verified_info.get('phone', '')

    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            phone = form.cleaned_data['phone_number']

            # Enforce strict server-side verification check (never trust frontend flags)
            session_token = verified_info.get('token', '')
            otp_record = None
            if session_token and verified_phone == phone:
                otp_record = OTPVerification.objects.filter(
                    session_token=session_token,
                    phone_number=phone,
                    is_verified=True,
                    consumed_at__isnull=True,
                ).order_by('-created_at').first()

            if not otp_record or timezone.now() > otp_record.expires_at:
                form.add_error('phone_number', "Please verify this mobile number with SMS OTP before registering.")
                messages.error(request, "Mobile verification required: Please send and verify the SMS OTP for your mobile number before creating your account.")
                return render(request, 'food/register.html', {
                    'form': form,
                    'verified_phone': '',
                })

            try:
                with transaction.atomic():
                    otp_record.consumed_at = timezone.now()
                    otp_record.save(update_fields=['consumed_at'])

                    user = User.objects.create_user(
                        username=form.cleaned_data['username'],
                        password=form.cleaned_data['password'],
                    )
                    lat, lng = validate_coordinates(form.cleaned_data['latitude'], form.cleaned_data['longitude'])
                    loc_confirmed = bool(form.cleaned_data.get('location_confirmed'))

                    CustomerProfile.objects.create(
                        user=user,
                        phone_number=phone,
                        address=form.cleaned_data['address'],
                        city=form.cleaned_data['city'],
                        latitude=lat,
                        longitude=lng,
                        location_confirmed=loc_confirmed,
                        credit_balance=0.00,
                    )

                request.session.pop('otp_verified', None)
                request.session.pop('otp_pending', None)
                request.session.modified = True

                try:
                    notify_new_customer_registration(user, phone)
                except Exception:
                    pass

                messages.success(
                    request,
                    f"Account '{user.username}' created and mobile number +91 {phone} verified! Please sign in to continue."
                )
                return redirect('login')
            except Exception as e:
                messages.error(request, f"Failed to complete registration: {e}")
        else:
            messages.error(request, "Please correct the errors in the registration form below.")
    else:
        form = CustomerRegistrationForm()

    return render(request, 'food/register.html', {
        'form': form,
        'verified_phone': verified_phone,
    })


# ==============================================================================
# 3. LEGACY OTP ROUTE COMPATIBILITY (Using Twilio Verify Only)
# ==============================================================================
def verify_otp(request):
    """Redirects to register page if no legacy session exists, or verifies via Twilio Verify."""
    messages.info(request, "OTP verification is integrated directly on the registration page.")
    return redirect('register')


def resend_otp(request):
    """Redirects to register page for Twilio Verify OTP resend."""
    return redirect('register')


# ==============================================================================
# 4. CUSTOMER LOGIN & LOGOUT
# ==============================================================================
def customer_login(request):
    """
    Customer Login using Django authentication:
    - Supports login using either Username OR registered Mobile number.
    - Always opens properly: if already logged in, shows active session with option
      to continue to dashboard or sign in to another account.
    - Safe redirect to requested next URL after authentication.
    """
    next_url = request.GET.get('next', 'home')
    if next_url == 'login':
        next_url = 'home'

    is_already_logged_in = request.user.is_authenticated

    if request.method == 'POST':
        form = CustomerLoginForm(request.POST)
        if form.is_valid():
            login_id = form.cleaned_data['username'].strip()
            password = form.cleaned_data['password']

            # 1. Try authenticating as username
            user = authenticate(request, username=login_id, password=password)

            # 2. If not found, check if login_id is a registered mobile number
            if user is None:
                norm = normalize_phone_number(login_id)
                candidate_phones = [login_id]
                if norm['is_valid']:
                    candidate_phones.extend([norm['national'], norm['e164']])

                profile = CustomerProfile.objects.filter(
                    phone_number__in=candidate_phones
                ).select_related('user').first()

                if profile:
                    user = authenticate(request, username=profile.user.username, password=password)

            if user is not None:
                if user.is_active:
                    auth_login(request, user)
                    messages.success(request, f"Welcome back, {user.username}!")
                    return redirect(next_url)
                else:
                    messages.error(request, "Your account has been deactivated. Please contact support.")
            else:
                messages.error(request, "Invalid username/mobile number or password. Please try again.")
    else:
        form = CustomerLoginForm()

    return render(request, 'food/login.html', {
        'form': form,
        'is_already_logged_in': is_already_logged_in,
        'current_user': request.user if is_already_logged_in else None,
        'next_url': next_url,
    })


def customer_logout(request):
    """
    Logs out the customer securely and ends the session.
    """
    auth_logout(request)
    messages.success(request, "You have been logged out successfully. See you soon!")
    return redirect('home')


# ==============================================================================
# 5. CUSTOMER PROFILE & ADDRESS MANAGEMENT
# ==============================================================================
@login_required
def customer_profile(request):
    """
    Customer Profile dashboard:
    - View/Edit address and mobile number.
    - Leaflet map to update pinned delivery location.
    - View wallet credit balance and summary of orders & subscriptions.
    """
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'phone_number': f"User{request.user.id}",
            'address': 'Madurai',
            'city': 'Madurai'
        }
    )

    if request.method == 'POST':
        form = CustomerProfileUpdateForm(request.POST, instance=profile)
        if form.is_valid():
            try:
                lat, lng = validate_coordinates(form.cleaned_data.get('latitude'), form.cleaned_data.get('longitude'))
                obj = form.save(commit=False)
                obj.latitude = lat
                obj.longitude = lng
                obj.location_confirmed = bool(form.cleaned_data.get('location_confirmed')) or (lat is not None and lng is not None)
                obj.save()
                messages.success(request, "Your delivery details and map location have been updated!")
                return redirect('profile')
            except ValueError as coord_err:
                messages.error(request, str(coord_err))
        else:
            messages.error(request, "Please check the form for errors.")
    else:
        form = CustomerProfileUpdateForm(instance=profile)

    recent_orders = Order.objects.filter(user=request.user).order_by('-created_at')[:5]
    active_subscriptions = CustomerSubscription.objects.filter(user=request.user, status='active')
    credit_transactions = CreditTransaction.objects.filter(user=request.user).order_by('-created_at')[:5]

    context = {
        'profile': profile,
        'form': form,
        'recent_orders': recent_orders,
        'active_subscriptions': active_subscriptions,
        'credit_transactions': credit_transactions,
    }
    return render(request, 'food/profile.html', context)


# ==============================================================================
# 6. CREDIT & PAYMENT MANAGEMENT SYSTEM
# ==============================================================================
from decimal import Decimal


@login_required(login_url='login')
def payment_dashboard(request):
    """
    Complete Customer Payment & Credit Management Dashboard:
    - Current Wallet Credit Balance
    - Total Amount Paid across all orders and plans
    - Pending / Due payments
    - Transparent Credit (+ Added) and Debit (- Deducted) Ledger
    - Official Payment Transaction records with unique references
    """
    summary = get_customer_payment_summary(request.user)

    payments = Payment.objects.filter(
        user=request.user
    ).select_related('order', 'subscription').order_by('-created_at')

    transactions = CreditTransaction.objects.filter(
        user=request.user
    ).order_by('-created_at')

    # Pending orders that might have COD or unpaid Razorpay status
    pending_orders = Order.objects.filter(
        user=request.user,
        status__in=['Pending', 'Order Placed', 'Confirmed', 'Order Confirmed', 'Preparing', 'Ready for Pickup', 'Out for Delivery']
    ).order_by('-created_at')

    context = {
        'summary': summary,
        'payments': payments,
        'transactions': transactions,
        'pending_orders': pending_orders,
        'wallet_balance': summary['wallet_balance'],
    }
    return render(request, 'food/payments.html', context)


@login_required(login_url='login')
def wallet_topup(request):
    """
    Allows customers to securely add funds to their FoodieHub wallet balance.
    Integrates with Razorpay Order generation and instant credit verification.
    """
    summary = get_customer_payment_summary(request.user)

    if request.method == 'POST':
        amount_raw = request.POST.get('amount', '0').strip()
        payment_method = request.POST.get('payment_method', 'online')
        action = request.POST.get('action', 'checkout')

        try:
            amount = Decimal(amount_raw)
            if amount < 50:
                messages.error(request, "Minimum top-up amount is ₹50.")
                return redirect('wallet_topup')
            if amount > 25000:
                messages.error(request, "Maximum top-up limit per transaction is ₹25,000.")
                return redirect('wallet_topup')
        except (ValueError, TypeError):
            messages.error(request, "Please enter a valid numeric amount.")
            return redirect('wallet_topup')

        # Generate genuine Razorpay order via Razorpay Orders API
        receipt_id = f"TOPUP-{request.user.id}-{int(timezone.now().timestamp())}"
        razorpay_order = create_razorpay_order(amount, receipt_id, notes={'user': request.user.username, 'purpose': 'topup'})

        if not razorpay_order.get('success'):
            messages.error(request, razorpay_order.get('error') or "Unable to start Razorpay top-up.")
            return redirect('wallet_topup')

        topup_payment = Payment.objects.create(
            payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
            user=request.user,
            amount=amount,
            payment_type='credit_topup',
            payment_method='razorpay',
            status='pending',
            razorpay_order_id=razorpay_order['order_id'],
            transaction_reference=razorpay_order['order_id'],
        )

        # Render Razorpay Checkout launch view
        return render(request, 'food/wallet_topup.html', {
            'summary': summary,
            'razorpay_order': razorpay_order,
            'topup_payment_id': topup_payment.payment_id,
            'amount': amount,
            'step': 'checkout'
        })

    return render(request, 'food/wallet_topup.html', {
        'summary': summary,
        'step': 'select_amount'
    })


@login_required(login_url='login')
@require_POST
def verify_razorpay_payment(request):
    """
    Backend callback endpoint that looks up the server-side Razorpay order ID stored in SQLite,
    verifies the payment signature using the official Razorpay SDK utility, fetches the server-side
    payment status from Razorpay API, confirms the order/wallet idempotently, and deducts stock once.
    """
    posted_order_id = request.POST.get('razorpay_order_id', '').strip()
    payment_id = request.POST.get('razorpay_payment_id', '').strip()
    signature = request.POST.get('razorpay_signature', '').strip()
    purpose = request.POST.get('purpose', 'order').strip()

    if not payment_id or not signature:
        return JsonResponse({'status': 'error', 'message': 'Missing Razorpay payment credentials.'}, status=400)

    updated_foods = []
    confirmed_order = None

    with transaction.atomic():
        if purpose == 'topup':
            internal_pay_id = request.POST.get('internal_payment_id', '').strip()
            qs = Payment.objects.select_for_update().filter(
                user=request.user,
                payment_type='credit_topup',
            )
            if internal_pay_id:
                existing_topup = qs.filter(payment_id=internal_pay_id).first()
            else:
                existing_topup = qs.filter(razorpay_order_id=posted_order_id).first()

            if not existing_topup or not existing_topup.razorpay_order_id:
                return JsonResponse({'status': 'error', 'message': 'Server-side top-up payment record not found.'}, status=400)

            if existing_topup.status == 'completed':
                profile = getattr(request.user, 'customer_profile', None)
                return JsonResponse({
                    'status': 'success',
                    'already_processed': True,
                    'new_balance': float(profile.credit_balance if profile else 0),
                    'redirect_url': '/payments/'
                })

            # Always use the Razorpay order ID stored in SQLite, never untrusted frontend input
            server_rzp_order_id = existing_topup.razorpay_order_id
            if posted_order_id and posted_order_id != server_rzp_order_id:
                return JsonResponse({'status': 'error', 'message': 'Razorpay order ID mismatch with server record.'}, status=400)

            if not verify_razorpay_signature(server_rzp_order_id, payment_id, signature):
                existing_topup.status = 'failed'
                existing_topup.failure_reason = 'Official Razorpay SDK signature verification failed.'
                existing_topup.save(update_fields=['status', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': 'Payment signature verification failed. Please retry.'}, status=400)

            fetch_res = fetch_razorpay_payment_details(
                payment_id,
                expected_order_id=server_rzp_order_id,
                expected_amount_inr=existing_topup.amount,
            )
            if not fetch_res.get('verified'):
                existing_topup.status = 'failed'
                existing_topup.razorpay_payment_id = payment_id
                existing_topup.failure_reason = str(fetch_res.get('error') or 'Payment not captured on Razorpay.')[:400]
                existing_topup.save(update_fields=['status', 'razorpay_payment_id', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': existing_topup.failure_reason}, status=400)

            new_balance, txn = credit_customer_wallet(
                user=request.user,
                amount=existing_topup.amount,
                category='topup',
                description="Wallet Top-Up via Razorpay Verified",
                reference=payment_id
            )
            existing_topup.status = 'completed'
            existing_topup.razorpay_payment_id = payment_id
            existing_topup.razorpay_signature = signature
            existing_topup.transaction_reference = payment_id
            existing_topup.failure_reason = ''
            existing_topup.save()
            return JsonResponse({'status': 'success', 'new_balance': float(new_balance), 'redirect_url': '/payments/'})

        elif purpose == 'order':
            order_number = request.POST.get('order_number', '').strip()
            order = get_object_or_404(
                Order.objects.select_for_update(),
                order_number=order_number,
                user=request.user
            )

            # Duplicate payment prevention before verifying or mutating state
            if Payment.objects.select_for_update().filter(order=order, status='completed').exists():
                return JsonResponse({
                    'status': 'success',
                    'already_processed': True,
                    'redirect_url': f"/orders/confirmation/{order.order_number}/"
                })

            # Retrieve server-side Razorpay Payment record created during checkout/retry
            payment = Payment.objects.select_for_update().filter(
                order=order,
                user=request.user,
                status__in=('pending', 'failed')
            ).order_by('-created_at').first()

            if not payment or not payment.razorpay_order_id:
                return JsonResponse({'status': 'error', 'message': 'Server payment record not found for this order.'}, status=400)

            # Always use the Razorpay order ID stored in SQLite, never untrusted frontend input
            server_rzp_order_id = payment.razorpay_order_id
            if posted_order_id and posted_order_id != server_rzp_order_id:
                payment.status = 'failed'
                payment.failure_reason = 'Submitted Razorpay order ID did not match server record.'
                payment.save(update_fields=['status', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': 'Payment order ID mismatch. Please retry payment.'}, status=400)

            # 1. Official Razorpay SDK cryptographic signature verification
            if not verify_razorpay_signature(server_rzp_order_id, payment_id, signature):
                payment.status = 'failed'
                payment.razorpay_payment_id = payment_id
                payment.failure_reason = 'Official Razorpay SDK signature verification failed.'
                payment.save(update_fields=['status', 'razorpay_payment_id', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': 'Payment signature verification failed. Please retry.'}, status=400)

            # 2. Strict server-side amount verification against database Order total
            if Decimal(str(payment.amount)) != Decimal(str(order.total_amount)):
                payment.status = 'failed'
                payment.failure_reason = 'Order amount mismatch detected during server verification.'
                payment.save(update_fields=['status', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': 'Payment amount verification failed.'}, status=400)

            # 3. Server-side fetch of payment status from Razorpay API
            fetch_res = fetch_razorpay_payment_details(
                payment_id,
                expected_order_id=server_rzp_order_id,
                expected_amount_inr=order.total_amount,
            )
            if not fetch_res.get('verified'):
                payment.status = 'failed'
                payment.razorpay_payment_id = payment_id
                payment.failure_reason = str(fetch_res.get('error') or 'Payment not captured on Razorpay.')[:400]
                payment.save(update_fields=['status', 'razorpay_payment_id', 'failure_reason'])
                return JsonResponse({'status': 'error', 'message': payment.failure_reason}, status=400)

            # Lock FoodItems and validate & deduct stock ONLY after verified + captured payment
            order_items = list(order.items.select_related('food_item'))
            food_ids = sorted(i.food_item_id for i in order_items if i.food_item_id)
            locked_foods = {
                f.id: f
                for f in FoodItem.objects.select_for_update().filter(id__in=food_ids).order_by('id')
            }

            for oi in order_items:
                if oi.food_item_id and oi.food_item_id in locked_foods:
                    lf = locked_foods[oi.food_item_id]
                    if lf.available_stock < oi.quantity:
                        payment.status = 'failed'
                        payment.failure_reason = f"Insufficient stock for '{lf.name}' during payment confirmation."
                        payment.save()
                        return JsonResponse({
                            'status': 'error',
                            'message': f"Sorry, '{lf.name}' ran out of stock before payment completed."
                        }, status=409)

            for oi in order_items:
                if oi.food_item_id and oi.food_item_id in locked_foods:
                    lf = locked_foods[oi.food_item_id]
                    lf.stock_quantity = max(0, lf.stock_quantity - oi.quantity)
                    if lf.stock_quantity == 0:
                        lf.is_available = False
                    lf.save(update_fields=['stock_quantity', 'is_available', 'updated_at'])
                    updated_foods.append(lf)

            payment.status = 'completed'
            payment.payment_method = 'razorpay'
            payment.razorpay_payment_id = payment_id
            payment.razorpay_signature = signature
            payment.transaction_reference = payment_id
            payment.failure_reason = ''
            payment.save()

            order.payment_method = 'razorpay'
            order.status = 'Order Confirmed'
            order.save(update_fields=['payment_method', 'status', 'updated_at'])
            confirmed_order = order

            # Clear cart after verified confirmation
            request.session['cart'] = {}
            request.session.modified = True
            try:
                Cart.objects.filter(user=request.user).delete()
            except Exception:
                pass

    if confirmed_order:
        try:
            notify_order_placed(confirmed_order)
            for f_obj in updated_foods:
                emit_stock_updated(f_obj)
        except Exception:
            pass
        return JsonResponse({
            'status': 'success',
            'redirect_url': f"/orders/confirmation/{confirmed_order.order_number}/"
        })

    return JsonResponse({'status': 'error', 'message': 'Unknown payment purpose.'}, status=400)


@login_required(login_url='login')
@require_POST
def razorpay_payment_failed(request):
    """
    Records a failed Razorpay payment attempt safely without reducing stock
    or marking the order confirmed, and provides retry info.
    """
    rzp_order_id = request.POST.get('razorpay_order_id', '').strip()
    rzp_payment_id = request.POST.get('razorpay_payment_id', '').strip()
    reason = request.POST.get('error_description', 'Payment was cancelled or failed at gateway.').strip()
    order_number = request.POST.get('order_number', '').strip()

    payment = Payment.objects.filter(
        user=request.user,
        razorpay_order_id=rzp_order_id
    ).exclude(status='completed').first()

    if payment:
        payment.status = 'failed'
        if rzp_payment_id:
            payment.razorpay_payment_id = rzp_payment_id
        payment.failure_reason = reason[:400]
        payment.save()

    return JsonResponse({
        'status': 'failed',
        'message': f"Payment failed: {reason}. No stock was deducted. You can retry payment now.",
        'order_number': order_number,
        'retry_url': f"/payments/retry/{order_number}/" if order_number else '/payments/',
    })


@login_required(login_url='login')
def retry_order_payment(request, order_number):
    """
    Allows customer to retry Razorpay payment on an unpaid or failed Order
    without creating duplicate orders, strictly using DB order total.
    """
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if order.status in ('Delivered', 'Cancelled'):
        messages.error(request, f"Order #{order_number} is already '{order.display_status}'.")
        return redirect('my_orders')

    if Payment.objects.filter(order=order, status='completed').exists():
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'error': 'This order is already paid.'}, status=400)
        messages.info(request, f"Order #{order_number} is already paid.")
        return redirect('order_confirmation', order_number=order_number)

    # Check stock availability before opening retry Razorpay checkout
    for oi in order.items.select_related('food_item'):
        if oi.food_item and oi.food_item.available_stock < oi.quantity:
            err = f"Cannot retry payment: '{oi.food_name}' only has {oi.food_item.available_stock} left in stock."
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': err}, status=400)
            messages.error(request, err)
            return redirect('my_orders')

    rzp_res = create_razorpay_order(
        order.total_amount,
        receipt_id=f"{order.order_number}-R{int(timezone.now().timestamp())}",
        notes={'order_number': order.order_number, 'retry': 'true'}
    )
    if not rzp_res.get('success'):
        err = rzp_res.get('error') or 'Unable to initialize Razorpay retry.'
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'error': err}, status=400)
        messages.error(request, err)
        return redirect('payments')

    Payment.objects.create(
        payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
        user=request.user,
        order=order,
        amount=order.total_amount,
        payment_type='order',
        payment_method='razorpay',
        status='pending',
        razorpay_order_id=rzp_res['order_id'],
        transaction_reference=rzp_res['order_id'],
    )

    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('format') == 'json':
        return JsonResponse({
            'success': True,
            'key_id': rzp_res['key_id'],
            'razorpay_order_id': rzp_res['order_id'],
            'amount_paise': rzp_res['amount_paise'],
            'currency': rzp_res['currency'],
            'order_number': order.order_number,
            'customer_name': request.user.username,
            'phone_number': order.phone_number,
        })

    return redirect('payments')


@login_required(login_url='login')
def settle_order_payment(request, order_number):
    """
    Allows a customer to settle any pending or Cash-on-Delivery order
    using their Wallet credit balance.
    """
    order = get_object_or_404(Order, order_number=order_number, user=request.user)

    if order.status in ['Delivered', 'Cancelled']:
        messages.error(request, f"Order #{order_number} is already '{order.status}'.")
        return redirect('my_orders')

    # Check if payment is already recorded
    existing_completed = Payment.objects.filter(order=order, status='completed').exists()
    if existing_completed:
        messages.info(request, f"Order #{order_number} is already paid.")
        return redirect('my_orders')

    # Debit wallet
    success, result, txn = debit_customer_wallet(
        user=request.user,
        amount=order.total_amount,
        category='daily_order',
        description=f"Payment for Order #{order.order_number}",
        reference=order.order_number
    )

    if not success:
        messages.error(request, f"Payment failed: {result}. Please top up your wallet first.")
        return redirect('payments')

    # Record payment and update order
    with transaction.atomic():
        order.payment_method = 'credit'
        order.payment_mode = 'credit'
        order.save()

        Payment.objects.create(
            payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
            user=request.user,
            order=order,
            amount=order.total_amount,
            payment_type='order',
            payment_method='credit',
            status='completed',
            transaction_reference=order.order_number
        )

    messages.success(request, f"Order #{order_number} (₹{order.total_amount:.2f}) paid successfully via Wallet Credit!")
    return redirect('payments')


# ==============================================================================
# 7. IN-APP OWNER & ADMIN MANAGEMENT PORTAL
# ==============================================================================
@login_required(login_url='login')
def admin_dashboard(request):
    """
    Dedicated in-app Admin & Executive Management Portal:
    - Real-time Analytics (Revenue, Customers, Orders, Subscriptions, Popular Items)
    - Order Management (Live Socket.IO updates + 7-stage status progression)
    - Food Catalog & Stock Management (Add new dish, upload image, price, limited stock)
    - Customer Directory (Mobile, City, Address, Pinned Map)
    - Subscription Tracking & Financial Passbook
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "Access restricted to authorized administrators.")
        return redirect('home')

    from django.db.models import Sum

    total_customers = CustomerProfile.objects.count()
    total_orders = Order.objects.count()
    pending_orders_count = Order.objects.filter(
        status__in=['Pending', 'Order Placed', 'Confirmed', 'Order Confirmed', 'Preparing', 'Ready for Pickup']
    ).count()
    active_subscriptions_count = CustomerSubscription.objects.filter(status='active', remaining_meals__gt=0).count()

    rev_agg = Payment.objects.filter(status='completed').aggregate(Sum('amount'))
    total_revenue = rev_agg['amount__sum'] or Decimal('0.00')

    popular_foods = OrderItem.objects.values('food_name').annotate(
        total_quantity=Sum('quantity')
    ).order_by('-total_quantity')[:6]

    recent_orders = Order.objects.select_related('user').prefetch_related('items').order_by('-created_at')[:35]
    foods = FoodItem.objects.select_related('category').order_by('category__display_order', 'name')
    categories = FoodCategory.objects.all().order_by('display_order', 'name')
    customers = CustomerProfile.objects.select_related('user').order_by('-created_at')[:25]
    subscriptions = CustomerSubscription.objects.select_related('user', 'plan').order_by('-created_at')[:25]
    payments = Payment.objects.select_related('user', 'order').order_by('-created_at')[:50]
    successful_payments_count = Payment.objects.filter(status='completed').count()
    failed_payments_count = Payment.objects.filter(status='failed').count()
    pending_payments_count = Payment.objects.filter(status='pending').count()

    low_stock_foods = [f for f in foods if f.is_low_stock]
    out_of_stock_foods = [f for f in foods if f.is_out_of_stock]
    in_stock_count = sum(1 for f in foods if not f.is_out_of_stock)

    context = {
        'total_customers': total_customers,
        'total_orders': total_orders,
        'pending_orders_count': pending_orders_count,
        'active_subscriptions_count': active_subscriptions_count,
        'total_revenue': total_revenue,
        'popular_foods': popular_foods,
        'recent_orders': recent_orders,
        'foods': foods,
        'categories': categories,
        'low_stock_foods': low_stock_foods,
        'out_of_stock_foods': out_of_stock_foods,
        'in_stock_count': in_stock_count,
        'low_stock_count': len(low_stock_foods),
        'out_of_stock_count': len(out_of_stock_foods),
        'customers': customers,
        'subscriptions': subscriptions,
        'payments': payments,
        'successful_payments_count': successful_payments_count,
        'failed_payments_count': failed_payments_count,
        'pending_payments_count': pending_payments_count,
        'wallet_balance': getattr(getattr(request.user, 'customer_profile', None), 'credit_balance', 0.00)
    }
    return render(request, 'food/admin_dashboard.html', context)


@login_required(login_url='login')
def kitchen_dashboard(request):
    """
    Live Kitchen Order Queue Dashboard for Kitchen Staff & Admins.
    Displays active incoming orders in real time via Socket.IO with sound notifications
    and one-click kitchen status controls.
    """
    roles = get_user_roles(request.user)
    if 'kitchen' not in roles and 'admin' not in roles:
        messages.error(request, "Access restricted to authorized kitchen staff and administrators.")
        return redirect('home')

    active_orders = Order.objects.filter(
        status__in=['Pending', 'Order Placed', 'Confirmed', 'Order Confirmed', 'Preparing', 'Ready for Pickup', 'Out for Delivery']
    ).select_related('user').prefetch_related('items').order_by('-created_at')

    completed_orders = Order.objects.filter(
        status__in=['Delivered', 'Cancelled']
    ).select_related('user').prefetch_related('items').order_by('-created_at')[:15]

    return render(request, 'food/kitchen_dashboard.html', {
        'active_orders': active_orders,
        'completed_orders': completed_orders,
    })


@login_required(login_url='login')
def admin_update_order_status(request, order_id):
    """
    Allows authorized Administrators or Kitchen Staff to update the live progress of an order.
    Customers are strictly blocked (HTTP 403 / Permission Denied).
    Saves status in SQLite, creates Notifications, and emits Socket.IO live updates.
    """
    roles = get_user_roles(request.user)
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('format') == 'json'

    if 'admin' not in roles and 'kitchen' not in roles:
        if is_ajax:
            return JsonResponse({'success': False, 'error': 'Permission denied. Customers cannot change order status.'}, status=403)
        messages.error(request, "Unauthorized access. Customers are not allowed to change order status.")
        return redirect('home')

    order = get_object_or_404(Order, id=order_id)
    if request.method == 'POST':
        new_status = request.POST.get('status', '').strip()
        if not new_status and request.content_type == 'application/json':
            try:
                body = json.loads(request.body.decode('utf-8'))
                new_status = str(body.get('status', '')).strip()
            except Exception:
                new_status = ''

        valid_statuses = [
            'Order Placed', 'Order Confirmed', 'Preparing', 'Ready for Pickup',
            'Out for Delivery', 'Delivered', 'Cancelled',
            'Pending', 'Confirmed',
        ]
        if new_status in valid_statuses:
            restored_foods = []
            with transaction.atomic():
                old_status = order.status
                order.status = new_status
                order.save()

                # Restore stock if transitioning into Cancelled from non-cancelled
                if new_status == 'Cancelled' and old_status != 'Cancelled':
                    for item in order.items.select_related('food_item'):
                        if item.food_item:
                            locked_food = FoodItem.objects.select_for_update().filter(id=item.food_item_id).first()
                            if locked_food:
                                locked_food.stock_quantity += item.quantity
                                if locked_food.stock_quantity > 0:
                                    locked_food.is_available = True
                                locked_food.save(update_fields=['stock_quantity', 'is_available', 'updated_at'])
                                restored_foods.append(locked_food)

            try:
                if new_status == 'Cancelled':
                    notify_order_cancelled(order, by_customer=False)
                else:
                    notify_order_status_updated(order)
                for f_obj in restored_foods:
                    emit_stock_updated(f_obj)
            except Exception:
                pass

            if is_ajax:
                return JsonResponse({
                    'success': True,
                    'message': f"Order #{order.order_number} updated to '{order.display_status}'.",
                    'order': serialize_order_payload(order),
                })

            messages.success(request, f"Order #{order.order_number} status updated to '{order.display_status}'.")
        else:
            if is_ajax:
                return JsonResponse({'success': False, 'error': 'Invalid order status requested.'}, status=400)
            messages.error(request, "Invalid order status requested.")

    next_target = request.POST.get('next') or request.META.get('HTTP_REFERER')
    if next_target and '/kitchen' in next_target:
        return redirect('kitchen_dashboard')
    return redirect('admin_dashboard')


@login_required(login_url='login')
def admin_toggle_food_availability(request, food_id):
    """
    Allows administrator to toggle dish availability (Available / Out of Stock).
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "Unauthorized access.")
        return redirect('home')

    food = get_object_or_404(FoodItem, id=food_id)
    if request.method == 'POST':
        food.is_available = not food.is_available
        if food.is_available and food.stock_quantity == 0:
            food.stock_quantity = 10
        food.save()
        try:
            emit_stock_updated(food)
        except Exception:
            pass
        status_text = "now Available" if food.is_available else "marked Out of Stock"
        messages.success(request, f"Dish '{food.name}' is {status_text}.")

    return redirect('admin_dashboard')


@login_required(login_url='login')
def admin_update_food_price(request, food_id):
    """
    Allows administrator to update the price of a menu item.
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "Unauthorized access.")
        return redirect('home')

    food = get_object_or_404(FoodItem, id=food_id)
    if request.method == 'POST':
        price_raw = request.POST.get('price', '').strip()
        try:
            new_price = Decimal(price_raw)
            if new_price > 0:
                food.price = new_price
                food.save()
                messages.success(request, f"Price for '{food.name}' updated to ₹{new_price:.2f}.")
            else:
                messages.error(request, "Price must be greater than zero.")
        except Exception:
            messages.error(request, "Invalid price entered.")

    return redirect('admin_dashboard')


@login_required(login_url='login')
def admin_update_food_stock(request, food_id):
    """
    Allows administrator to update stock quantity and optionally upload/replace a food image.
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "Unauthorized access.")
        return redirect('home')

    food = get_object_or_404(FoodItem, id=food_id)
    if request.method == 'POST':
        stock_raw = request.POST.get('stock_quantity', '').strip()
        price_raw = request.POST.get('price', '').strip()
        uploaded_img = request.FILES.get('image')

        try:
            if stock_raw != '':
                new_stock = int(stock_raw)
                if new_stock < 0:
                    raise ValueError("Stock cannot be negative.")
                food.stock_quantity = new_stock
                food.is_available = new_stock > 0

            if price_raw != '':
                new_price = Decimal(price_raw)
                if new_price > 0:
                    food.price = new_price

            if uploaded_img:
                food.image = uploaded_img

            food.save()
            try:
                emit_stock_updated(food)
            except Exception:
                pass
            messages.success(request, f"Updated '{food.name}' (Stock: {food.stock_quantity}, Price: ₹{food.price:.2f}).")
        except Exception as exc:
            messages.error(request, f"Could not update '{food.name}': {exc}")

    return redirect('admin_dashboard')


@login_required(login_url='login')
def admin_add_food_item(request):
    """
    Allows administrator to create a new FoodItem directly from the Owner Dashboard
    with image upload and stock quantity.
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "Unauthorized access.")
        return redirect('home')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        category_id = request.POST.get('category')
        price_raw = request.POST.get('price', '0').strip()
        stock_raw = request.POST.get('stock_quantity', '20').strip()
        description = request.POST.get('description', '').strip()
        tag = request.POST.get('tag', '').strip()
        is_veg = request.POST.get('is_vegetarian') == 'on'
        uploaded_img = request.FILES.get('image')

        try:
            category = get_object_or_404(FoodCategory, id=category_id)
            price = Decimal(price_raw)
            stock_qty = int(stock_raw)
            if not name or price <= 0 or stock_qty < 0:
                raise ValueError("Please provide a valid dish name, positive price, and non-negative stock.")

            food = FoodItem.objects.create(
                category=category,
                name=name,
                description=description,
                price=price,
                stock_quantity=stock_qty,
                is_available=stock_qty > 0,
                is_vegetarian=is_veg,
                tag=tag,
                image=uploaded_img,
            )
            try:
                emit_stock_updated(food)
            except Exception:
                pass
            messages.success(request, f"New dish '{food.name}' added to the menu with {stock_qty} units in stock!")
        except Exception as exc:
            messages.error(request, f"Failed to add food item: {exc}")

    return redirect('admin_dashboard')


# ==============================================================================
# 8. REAL-TIME SOCKET.IO TOKEN & NOTIFICATION API ENDPOINTS
# ==============================================================================
@login_required(login_url='login')
def api_socket_token(request):
    """Returns a fresh signed Socket.IO authentication token for the current user."""
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
    return JsonResponse({
        'token': generate_socket_token(request.user),
        'roles': get_user_roles(request.user),
        'unread_count': unread_count,
    })


@login_required(login_url='login')
def api_notifications(request):
    """Returns the authenticated user's notification history and unread count."""
    notifs = Notification.objects.filter(user=request.user).select_related('order').order_by('-created_at')[:25]
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
    return JsonResponse({
        'unread_count': unread_count,
        'notifications': [serialize_notification(n) for n in notifs],
    })


@login_required(login_url='login')
@require_POST
def api_notifications_mark_read(request):
    """Marks one or all notifications belonging to the authenticated user as read."""
    notif_id = request.POST.get('notification_id')
    if notif_id:
        Notification.objects.filter(id=notif_id, user=request.user).update(is_read=True)
    else:
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)

    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
    return JsonResponse({'success': True, 'unread_count': unread_count})


# ==============================================================================
# 9. LIVE LOCATION GEOCODING (NOMINATIM POLICY-COMPLIANT), SEARCH & TRACKING APIS
# ==============================================================================
def api_reverse_geocode(request):
    """
    Server-side OpenStreetMap Nominatim reverse geocoding helper.
    Follows Nominatim Usage Policy:
    - Custom descriptive User-Agent header.
    - Caching (1 hour per ~11m rounded coordinate) + 1 req/sec rate protection.
    """
    import requests as http_requests

    try:
        lat, lng = validate_coordinates(request.GET.get('lat'), request.GET.get('lng'))
        if lat is None or lng is None:
            return JsonResponse({'success': False, 'error': 'Latitude and longitude are required.'}, status=400)
    except ValueError as err:
        return JsonResponse({'success': False, 'error': str(err)}, status=400)

    cache_key = f"nom_rev_{round(lat, 4)}_{round(lng, 4)}"
    cached = cache.get(cache_key)
    if cached:
        return JsonResponse(cached)

    # Respect Nominatim 1 req/sec rate policy
    last_req_ts = cache.get('nom_last_req_ts', 0)
    now_ts = time.time()
    if now_ts - last_req_ts < 1.0:
        time.sleep(1.0 - (now_ts - last_req_ts))
    cache.set('nom_last_req_ts', time.time(), 10)

    try:
        r = http_requests.get(
            'https://nominatim.openstreetmap.org/reverse',
            params={'format': 'jsonv2', 'lat': lat, 'lon': lng, 'addressdetails': 1, 'accept-language': 'en'},
            headers={'User-Agent': 'FoodieHub-TasteOfMadurai/1.0 (contact@foodiehub.local)'},
            timeout=7
        )
        if r.status_code == 200:
            data = r.json()
            if data and data.get('display_name'):
                addr = data.get('address', {})
                city_name = addr.get('city') or addr.get('town') or addr.get('village') or addr.get('state_district') or 'Madurai'
                payload = {
                    'success': True,
                    'address': data['display_name'],
                    'city': city_name,
                    'latitude': lat,
                    'longitude': lng,
                }
                cache.set(cache_key, payload, 3600)
                return JsonResponse(payload)
    except Exception:
        pass

    return JsonResponse({
        'success': True,
        'address': f"Pinned Location ({lat:.6f}, {lng:.6f}), Madurai",
        'city': 'Madurai',
        'latitude': lat,
        'longitude': lng,
        'fallback': True,
    })


def api_search_location(request):
    """
    Server-side OpenStreetMap Nominatim location search helper (streets, areas, landmarks, cities).
    Follows Nominatim Usage Policy with User-Agent, caching, and rate-limiting.
    """
    import requests as http_requests

    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'success': False, 'error': 'Please enter a street, area, landmark, or city to search.'}, status=400)

    cache_key = f"nom_search_{query.lower()[:80]}"
    cached = cache.get(cache_key)
    if cached:
        return JsonResponse(cached)

    last_req_ts = cache.get('nom_last_req_ts', 0)
    now_ts = time.time()
    if now_ts - last_req_ts < 1.0:
        time.sleep(1.0 - (now_ts - last_req_ts))
    cache.set('nom_last_req_ts', time.time(), 10)

    try:
        r = http_requests.get(
            'https://nominatim.openstreetmap.org/search',
            params={
                'format': 'json',
                'limit': 5,
                'q': query,
                'countrycodes': 'in',
                'addressdetails': 1,
                'accept-language': 'en',
            },
            headers={'User-Agent': 'FoodieHub-TasteOfMadurai/1.0 (contact@foodiehub.local)'},
            timeout=7
        )
        if r.status_code == 200:
            items = r.json()
            if items:
                first = items[0]
                addr = first.get('address', {})
                city_name = addr.get('city') or addr.get('town') or addr.get('village') or addr.get('state_district') or 'Madurai'
                payload = {
                    'success': True,
                    'latitude': round(float(first['lat']), 6),
                    'longitude': round(float(first['lon']), 6),
                    'address': first.get('display_name', query),
                    'city': city_name,
                    'suggestions': [
                        {
                            'display_name': it.get('display_name', ''),
                            'latitude': round(float(it['lat']), 6),
                            'longitude': round(float(it['lon']), 6),
                            'city': (it.get('address') or {}).get('city') or (it.get('address') or {}).get('town') or 'Madurai',
                        }
                        for it in items[:5]
                    ],
                }
                cache.set(cache_key, payload, 3600)
                return JsonResponse(payload)
    except Exception:
        pass

    return JsonResponse({
        'success': False,
        'error': 'Location not found. Try a clearer Madurai street/landmark or click directly on the map.'
    }, status=404)


@login_required(login_url='login')
@require_POST
def api_delivery_location_update(request, order_id):
    """
    HTTP fallback endpoint for authorized kitchen/admin/delivery staff to push live GPS coordinates
    for an active delivery order over Socket.IO.
    """
    roles = get_user_roles(request.user)
    if 'admin' not in roles and 'kitchen' not in roles:
        return JsonResponse({'success': False, 'error': 'Permission denied.'}, status=403)

    order = get_object_or_404(Order, id=order_id)
    if order.status in ('Delivered', 'Cancelled'):
        return JsonResponse({'success': False, 'stop': True, 'error': f"Tracking stopped: Order #{order.order_number} is {order.status}."}, status=400)

    raw_body = {}
    if request.content_type == 'application/json':
        try:
            raw_body = json.loads(request.body.decode('utf-8'))
        except Exception:
            raw_body = {}

    try:
        lat, lng = validate_coordinates(
            raw_body.get('latitude', request.POST.get('latitude')),
            raw_body.get('longitude', request.POST.get('longitude')),
        )
        if lat is None or lng is None:
            raise ValueError('Latitude and longitude are required.')
    except ValueError as err:
        return JsonResponse({'success': False, 'error': str(err)}, status=400)

    from .realtime_service import emit_to_socketio
    payload = {
        'order_id': order.id,
        'order_number': order.order_number,
        'latitude': lat,
        'longitude': lng,
        'updated_by': request.user.username,
        'timestamp': timezone.localtime(timezone.now()).strftime('%I:%M:%S %p'),
    }
    emit_to_socketio('delivery_location_updated', [f'user_{order.user_id}', 'admins', 'kitchen'], payload)
    return JsonResponse({'success': True, 'payload': payload})


@login_required(login_url='login')
@require_POST
def api_save_customer_location(request):
    """
    Immediately saves and confirms the logged-in customer's delivery address, city,
    latitude, and longitude to their CustomerProfile in SQLite.
    """
    raw_body = {}
    if request.content_type == 'application/json':
        try:
            raw_body = json.loads(request.body.decode('utf-8'))
        except Exception:
            raw_body = {}

    address = str(raw_body.get('address') or request.POST.get('address') or '').strip()
    city = str(raw_body.get('city') or request.POST.get('city') or 'Madurai').strip()
    lat_raw = raw_body.get('latitude') if 'latitude' in raw_body else request.POST.get('latitude')
    lng_raw = raw_body.get('longitude') if 'longitude' in raw_body else request.POST.get('longitude')

    if not address:
        return JsonResponse({'success': False, 'error': 'Please enter or select a delivery address before confirming.'}, status=400)

    try:
        lat, lng = validate_coordinates(lat_raw, lng_raw)
    except ValueError as err:
        return JsonResponse({'success': False, 'error': str(err)}, status=400)

    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={'phone_number': f"User{request.user.id}", 'address': address, 'city': city or 'Madurai'}
    )
    profile.address = address
    profile.city = city or 'Madurai'
    profile.latitude = lat
    profile.longitude = lng
    profile.location_confirmed = True
    profile.save(update_fields=['address', 'city', 'latitude', 'longitude', 'location_confirmed', 'updated_at'])

    return JsonResponse({
        'success': True,
        'message': 'Delivery location confirmed and saved to your profile!',
        'address': profile.address,
        'city': profile.city,
        'latitude': float(profile.latitude) if profile.latitude is not None else None,
        'longitude': float(profile.longitude) if profile.longitude is not None else None,
        'location_confirmed': profile.location_confirmed,
    })


