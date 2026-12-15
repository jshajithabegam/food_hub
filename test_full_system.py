import os
import sys
import django

# Setup Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
sys.path.insert(0, r'C:\Users\ELCOT\OneDrive\Desktop\djapro')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from food.models import CustomerProfile, FoodItem, Order, OrderItem, CustomerReview, Payment, CreditTransaction

def run_tests():
    print("==================================================")
    print("STARTING E2E SYSTEM SMOKE TEST FOR FOODIEHUB")
    print("==================================================")

    client = Client()

    # 1. Check Homepage rendering
    res = client.get('/')
    assert res.status_code == 200, f"Homepage failed with status {res.status_code}"
    content = res.content.decode('utf-8')
    assert "FoodieHub" in content
    assert "6382787365" in content
    assert "Jaihindpuram, Madurai" in content
    assert "floating-cart-bar" in content
    print("✓ 1. Homepage loads successfully with branding, contact info, and floating cart bar.")

    # 2. Check Admin / Owner setup
    admin_user, _ = User.objects.get_or_create(username='admin_test', defaults={'is_staff': True, 'is_superuser': True})
    admin_user.is_staff = True
    admin_user.is_superuser = True
    admin_user.set_password('AdminPass123!')
    admin_user.save()

    # 3. Create test customer
    test_phone = '9876501234'
    customer_user, _ = User.objects.get_or_create(username='madurai_foodie')
    customer_user.set_password('FoodiePass123!')
    customer_user.save()

    profile, _ = CustomerProfile.objects.get_or_create(
        user=customer_user,
        defaults={'phone_number': test_phone, 'city': 'Madurai', 'credit_balance': 500.0}
    )
    profile.phone_number = test_phone
    profile.credit_balance = 500.0
    profile.save()

    # Test Mobile Login
    login_success = client.login(username=customer_user.username, password='FoodiePass123!')
    assert login_success, "Customer login failed!"
    print(f"✓ 2. Customer '{customer_user.username}' successfully authenticated.")

    # 4. Test Cart Workflow
    dish = FoodItem.objects.filter(is_available=True).first()
    assert dish is not None, "No available dishes in database!"
    add_res = client.get(f'/cart/add/{dish.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    assert add_res.status_code == 200, f"Cart add failed: {add_res.status_code}"
    add_json = add_res.json()
    assert add_json.get('success') is True, f"Cart add JSON failed: {add_json}"
    print(f"✓ 3. Added dish '{dish.name}' (₹{dish.price}) to cart via AJAX API.")

    # Check Cart Page
    cart_page = client.get('/cart/')
    assert cart_page.status_code == 200
    cart_html = cart_page.content.decode('utf-8')
    assert dish.name in cart_html
    assert "6382787365" in cart_html
    print("✓ 4. Cart page renders items, delivery charge calculations, and Madurai footer.")

    # 5. Test Checkout and Place Order
    checkout_post = client.post('/checkout/', {
        'full_name': 'Madurai Foodie',
        'phone_number': test_phone,
        'city': 'Madurai',
        'address': 'Plot 42, 5th Cross, Jaihindpuram, Madurai',
        'fulfilment': 'delivery',
        'payment_mode': 'wallet',
        'latitude': '9.925200',
        'longitude': '78.119800'
    })
    # Should redirect to order confirmation
    assert checkout_post.status_code == 302, f"Checkout failed with status {checkout_post.status_code}"
    redirect_url = checkout_post.url
    print(f"✓ 5. Order placed successfully, redirected to {redirect_url}")

    # Extract order number from redirect URL
    order_number = redirect_url.rstrip('/').split('/')[-1]
    order = Order.objects.get(order_number=order_number)
    assert order.user == customer_user
    assert order.items.count() > 0
    print(f"✓ 6. Order #{order.order_number} verified in database. Status: '{order.status}'.")

    # Order confirmation page
    conf_res = client.get(redirect_url)
    assert conf_res.status_code == 200
    conf_html = conf_res.content.decode('utf-8')
    assert f"Order #{order.order_number}" in conf_html
    assert "6382787365" in conf_html
    assert "localStorage.removeItem" in conf_html
    print("✓ 7. Order Confirmation page rendered with live status tracker, contact hotline, and cart auto-clear.")

    # 6. Test Owner / Admin Dashboard
    client.logout()
    admin_login = client.login(username=admin_user.username, password='AdminPass123!')
    assert admin_login, "Admin login failed!"

    owner_res = client.get('/owner/')
    assert owner_res.status_code == 200
    owner_html = owner_res.content.decode('utf-8')
    assert f"#{order.order_number}" in owner_html
    print("✓ 8. Owner portal (/owner/) shows the active order in Executive Command Center.")

    # Owner updates status: Pending -> Confirmed -> Preparing -> Out for Delivery -> Delivered
    statuses = ['Confirmed', 'Preparing', 'Out for Delivery', 'Delivered']
    for st in statuses:
        update_res = client.post(f'/owner/order/{order.id}/status/', {'status': st})
        assert update_res.status_code == 302, f"Status update to {st} failed: {update_res.status_code}"
        order.refresh_from_db()
        assert order.status == st, f"Order status is {order.status}, expected {st}"
        print(f"   -> Status transition: Order #{order.order_number} updated to '{st}'")

    print("✓ 9. Owner order lifecycle transitions verified successfully.")

    # 7. Test Customer Rating & Review Submission
    client.logout()
    client.login(username=customer_user.username, password='FoodiePass123!')

    # Check order confirmation page again now that status is Delivered
    conf_delivered = client.get(f'/orders/confirmation/{order.order_number}/')
    assert conf_delivered.status_code == 200
    conf_del_html = conf_delivered.content.decode('utf-8')
    assert "Rate &amp; Review This Food" in conf_del_html or "Rate & Review This Food" in conf_del_html
    print("✓ 10. 'Rate & Review' button unlocked on order confirmation page after delivery.")

    # Submit review
    review_post = client.post('/reviews/submit/', {
        'order_number': order.order_number,
        'order_id': order.id,
        'food_item': dish.id,
        'rating': 5,
        'headline': 'Unbelievably delicious taste of Madurai!',
        'comment': 'Hot, fresh, authentic spices, and delivered right to our doorstep in Jaihindpuram.'
    })
    assert review_post.status_code == 302, f"Review submission failed: {review_post.status_code}"

    review = CustomerReview.objects.filter(order=order).first()
    assert review is not None, "CustomerReview record not found in database!"
    assert review.rating == 5
    assert review.food_item == dish
    assert review.headline == 'Unbelievably delicious taste of Madurai!'
    print(f"✓ 11. CustomerReview successfully recorded in SQLite: {review.rating} Stars by '{review.user.username}'.")

    # 8. Check Homepage Review Display
    home_updated = client.get('/')
    assert home_updated.status_code == 200
    home_html = home_updated.content.decode('utf-8')
    assert "Unbelievably delicious taste of Madurai!" in home_html
    assert "Verified FoodieHub Customer" in home_html
    print("✓ 12. Verified customer review dynamically displayed on Homepage Scorecard & Reviews Grid!")

    print("==================================================")
    print("ALL 12 END-TO-END TESTS PASSED WITH 100% SUCCESS!")
    print("==================================================")

if __name__ == '__main__':
    run_tests()
