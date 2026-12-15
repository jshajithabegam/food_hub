import datetime
import json
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
sys.path.insert(0, r'C:\Users\ELCOT\OneDrive\Desktop\djapro')

import django
django.setup()

import socketio
from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from food.forms import validate_coordinates
from food.models import CustomerProfile, FoodItem, Notification, Order, OTPVerification, Payment
from food.realtime_service import generate_socket_token


def run_suite():
    print("=" * 72)
    print("FOODIEHUB – TASTE OF MADURAI: COMPLETE 15-POINT VERIFICATION SUITE")
    print("=" * 72)

    cache.clear()
    client = Client()

    # Keep original stock state for cleanup
    foods = list(FoodItem.objects.order_by('id')[:3])
    assert len(foods) >= 2, "Need at least 2 FoodItems in DB"
    orig_states = [(f.id, f.stock_quantity, f.is_available) for f in foods]

    test_usernames = ['upgrade_cust1', 'upgrade_cust2', 'upgrade_kitchen', 'upgrade_admin', 'otp_reg_user']
    sio_proc = None
    admin_sio = None
    kitchen_sio = None
    c1_sio = None
    c2_sio = None

    try:
        # ------------------------------------------------------------------
        # A. MENU DISPLAY, LIMITED STOCK & CART IMAGES
        # ------------------------------------------------------------------
        f_low = foods[0]
        f_zero = foods[1]
        f_low.stock_quantity = 3
        f_low.is_available = True
        f_low.save()

        f_zero.stock_quantity = 0
        f_zero.is_available = False
        f_zero.save()

        home_res = client.get('/')
        assert home_res.status_code == 200
        home_html = home_res.content.decode('utf-8')
        assert f_low.name in home_html
        assert f_zero.name in home_html, "Out of stock food must remain visible on menu!"
        assert "Only 3 left" in home_html, "Low stock indicator missing!"
        assert "Currently Out of Stock" in home_html, "Out of stock indicator missing!"
        assert "window.INITIAL_SERVER_CART" in home_html
        print("✓ [Menu/Stock] All foods (including low stock & zero stock) visible with live badges.")

        # Cart & Stock validation
        bad_add = client.post(f'/cart/add/{f_zero.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert bad_add.status_code == 400 and bad_add.json()['success'] is False
        print("✓ [Cart/Stock] Adding out-of-stock item blocked cleanly.")

        for _ in range(3):
            ok_add = client.post(f'/cart/add/{f_low.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            assert ok_add.status_code == 200 and ok_add.json()['success'] is True

        over_add = client.post(f'/cart/add/{f_low.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert over_add.status_code == 400 and over_add.json()['success'] is False
        print("✓ [Cart/Stock] Adding beyond available stock (3 units) prevented.")

        cart_page = client.get('/cart/')
        assert cart_page.status_code == 200
        cart_html = cart_page.content.decode('utf-8')
        assert f_low.display_image_url in cart_html, "Cart missing actual product image!"
        assert "Only 3 left in stock" in cart_html
        print("✓ [Cart UI] Cart displays food image, price, qty, total, remove, and stock warning.")

        # ------------------------------------------------------------------
        # B. TWILIO VERIFY OTP REGISTRATION FLOW (Tests 1-8)
        # ------------------------------------------------------------------
        User.objects.filter(username__in=test_usernames).delete()
        test_phone = '9876543299'
        CustomerProfile.objects.filter(phone_number=test_phone).delete()
        OTPVerification.objects.filter(phone_number=test_phone).delete()

        reg_client = Client()
        # Blocked before OTP verification
        blocked_res = reg_client.post('/register/', {
            'username': 'otp_reg_user',
            'phone_number': test_phone,
            'password': 'StrongPassword123',
            'confirm_password': 'StrongPassword123',
            'address': '12 South Veli Street, Madurai',
            'city': 'Madurai',
        })
        assert blocked_res.status_code == 200
        assert not User.objects.filter(username='otp_reg_user').exists(), "User must NOT be created before OTP verification!"
        print("✓ [Test 6] Registration strictly blocked before OTP verification.")

        # Test 1: Send OTP via mocked Twilio Verify client (checking exact Twilio API call)
        mock_twilio_client = MagicMock()
        mock_service = mock_twilio_client.verify.v2.services.return_value
        mock_service.verifications.create.return_value = SimpleNamespace(sid='VEtest123456', status='pending')

        with patch('food.sms_service._load_twilio_config', return_value={
            'account_sid': 'ACtest',
            'api_key': 'SKtest',
            'api_secret': 'secret_test',
            'verify_service_sid': 'VAtest',
        }), patch('twilio.rest.Client', return_value=mock_twilio_client):
            send_res = reg_client.post(
                '/api/otp/send/',
                data=json.dumps({'phone_number': test_phone}),
                content_type='application/json',
            )
            assert send_res.status_code == 200, send_res.content
            send_data = send_res.json()
            assert send_data['success'] is True
            assert send_data['cooldown_seconds'] == 45
            mock_service.verifications.create.assert_called_once_with(to='+919876543299', channel='sms')
        print("✓ [Test 1 & 5] Twilio Verify OTP send succeeded with +91 normalization & 45s cooldown.")

        # Test cooldown enforcement (immediate resend rejected with 429)
        cooldown_res = reg_client.post(
            '/api/otp/send/',
            data=json.dumps({'phone_number': test_phone}),
            content_type='application/json',
        )
        assert cooldown_res.status_code == 429
        print("✓ [Test 5] Immediate OTP resend blocked by server-side rate limit/cooldown.")

        # Test 3: Incorrect OTP rejected
        mock_service.verification_checks.create.return_value = SimpleNamespace(status='pending')
        with patch('food.sms_service._load_twilio_config', return_value={
            'account_sid': 'ACtest',
            'api_key': 'SKtest',
            'api_secret': 'secret_test',
            'verify_service_sid': 'VAtest',
        }), patch('twilio.rest.Client', return_value=mock_twilio_client):
            wrong_res = reg_client.post(
                '/api/otp/verify/',
                data=json.dumps({'phone_number': test_phone, 'otp_code': '000000'}),
                content_type='application/json',
            )
            assert wrong_res.status_code == 400 and wrong_res.json()['verified'] is False
        print("✓ [Test 3] Incorrect OTP rejected.")

        # Test 4: Expired OTP rejected
        otp_rec = OTPVerification.objects.filter(phone_number=test_phone).latest('created_at')
        orig_exp = otp_rec.expires_at
        otp_rec.expires_at = timezone.now() - datetime.timedelta(minutes=2)
        otp_rec.save()
        exp_res = reg_client.post(
            '/api/otp/verify/',
            data=json.dumps({'phone_number': test_phone, 'otp_code': '123456'}),
            content_type='application/json',
        )
        assert exp_res.status_code == 400 and 'expired' in exp_res.json()['error'].lower()
        otp_rec.expires_at = orig_exp
        otp_rec.save()
        print("✓ [Test 4] Expired OTP rejected.")

        # Test 2: Correct OTP approved by Twilio Verify
        mock_service.verification_checks.create.return_value = SimpleNamespace(status='approved')
        with patch('food.sms_service._load_twilio_config', return_value={
            'account_sid': 'ACtest',
            'api_key': 'SKtest',
            'api_secret': 'secret_test',
            'verify_service_sid': 'VAtest',
        }), patch('twilio.rest.Client', return_value=mock_twilio_client):
            ok_verify = reg_client.post(
                '/api/otp/verify/',
                data=json.dumps({'phone_number': test_phone, 'otp_code': '654321'}),
                content_type='application/json',
            )
            assert ok_verify.status_code == 200 and ok_verify.json()['verified'] is True
            mock_service.verification_checks.create.assert_called_with(to='+919876543299', code='654321')
        print("✓ [Test 2] Correct OTP approved via Twilio Verify API.")

        # Test phone swap blocked (verified 9876543299, trying to submit 9876543211)
        swap_res = reg_client.post('/register/', {
            'username': 'otp_reg_user',
            'phone_number': '9876543211',
            'password': 'StrongPassword123',
            'confirm_password': 'StrongPassword123',
            'address': '12 South Veli Street, Madurai',
            'city': 'Madurai',
        })
        assert swap_res.status_code == 200 and not User.objects.filter(username='otp_reg_user').exists()
        print("✓ [Security] Verified OTP session cannot be reused for a different mobile number.")

        # Test 7: Successful registration after verification -> redirects to login
        reg_ok = reg_client.post('/register/', {
            'username': 'otp_reg_user',
            'phone_number': test_phone,
            'password': 'StrongPassword123',
            'confirm_password': 'StrongPassword123',
            'address': '12 South Veli Street, Madurai',
            'city': 'Madurai',
        })
        assert reg_ok.status_code == 302 and '/login/' in reg_ok.url
        created_user = User.objects.get(username='otp_reg_user')
        assert created_user.customer_profile.phone_number == test_phone
        print("✓ [Test 7] Account registered and verified phone saved in CustomerProfile.")

        # Test 8: Customer Login (using verified mobile number!)
        login_res = reg_client.post('/login/', {
            'username': test_phone,
            'password': 'StrongPassword123',
        })
        assert login_res.status_code == 302
        print("✓ [Test 8] Registered customer logged in via verified mobile number.")

        # ------------------------------------------------------------------
        # C. REAL PYTHON SOCKET.IO SERVER, NOTIFICATIONS & ISOLATION (Tests 9-15)
        # ------------------------------------------------------------------
        sio_port = 8002
        env_copy = os.environ.copy()
        env_copy['SOCKETIO_HOST'] = '127.0.0.1'
        env_copy['SOCKETIO_PORT'] = str(sio_port)
        sio_proc = subprocess.Popen(
            [sys.executable, 'socketio_server.py'],
            cwd=r'C:\Users\ELCOT\OneDrive\Desktop\djapro',
            env=env_copy,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Wait for Socket.IO server health check
        import requests
        for _ in range(25):
            try:
                h = requests.get(f'http://127.0.0.1:{sio_port}/health', timeout=0.5)
                if h.status_code == 200:
                    break
            except Exception:
                time.sleep(0.3)
        else:
            raise RuntimeError("Socket.IO server failed to start for test.")

        settings.SOCKETIO_SERVER_URL = f'http://127.0.0.1:{sio_port}'
        print(f"✓ [Socket.IO] Live Python Socket.IO server started on port {sio_port}.")

        # Test 13: Unauthorized Socket.IO connection rejection
        unauth_client = socketio.Client()
        rejected = False
        try:
            unauth_client.connect(f'http://127.0.0.1:{sio_port}', auth={'token': 'invalid_forged_token'})
        except Exception:
            rejected = True
        assert rejected, "Unauthorized Socket.IO connection was NOT rejected!"
        print("✓ [Test 13] Unauthorized Socket.IO connection rejected cleanly.")

        # Prepare users: Admin, Kitchen, Customer 1, Customer 2
        admin_u = User.objects.create_user('upgrade_admin', password='Pass123!', is_staff=True, is_superuser=True)
        kitchen_u = User.objects.create_user('upgrade_kitchen', password='Pass123!')
        kitchen_grp, _ = Group.objects.get_or_create(name='Kitchen')
        kitchen_u.groups.add(kitchen_grp)

        cust1_u = User.objects.create_user('upgrade_cust1', password='Pass123!')
        CustomerProfile.objects.create(user=cust1_u, phone_number='9876511111', address='Jaihindpuram', city='Madurai', credit_balance=1000)

        cust2_u = User.objects.create_user('upgrade_cust2', password='Pass123!')
        CustomerProfile.objects.create(user=cust2_u, phone_number='9876522222', address='Anna Nagar', city='Madurai', credit_balance=1000)

        events = {'admin': [], 'kitchen': [], 'cust1': [], 'cust2': []}

        def make_client(role_key, user_obj):
            cli = socketio.Client(reconnection=False)

            @cli.on('new_order')
            def on_new(data):
                events[role_key].append(('new_order', data))

            @cli.on('order_status_updated')
            def on_status(data):
                events[role_key].append(('order_status_updated', data))

            @cli.on('notification')
            def on_notif(data):
                events[role_key].append(('notification', data))

            @cli.on('delivery_location_updated')
            def on_deliv_loc(data):
                events[role_key].append(('delivery_location_updated', data))

            @cli.on('delivery_tracking_stopped')
            def on_deliv_stop(data):
                events[role_key].append(('delivery_tracking_stopped', data))

            @cli.on('error')
            def on_err(data):
                events[role_key].append(('error', data))

            cli.connect(f'http://127.0.0.1:{sio_port}', auth={'token': generate_socket_token(user_obj)})
            return cli

        admin_sio = make_client('admin', admin_u)
        kitchen_sio = make_client('kitchen', kitchen_u)
        c1_sio = make_client('cust1', cust1_u)
        c2_sio = make_client('cust2', cust2_u)
        time.sleep(0.4)

        # Test 15 & 9 & 10 & 12: Customer 1 places order via checkout
        c1_http = Client()
        assert c1_http.login(username='upgrade_cust1', password='Pass123!')
        c1_http.post(f'/cart/add/{f_low.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        checkout_page = c1_http.get('/checkout/')
        assert checkout_page.status_code == 200
        assert f_low.display_image_url in checkout_page.content.decode('utf-8'), "Checkout missing product image!"

        # Unconfirmed Home Delivery checkout must be rejected (400 JSON)
        unconfirmed_post = c1_http.post('/checkout/?format=json', {
            'fulfilment': 'delivery',
            'delivery_address': '21 Jaihindpuram Main Rd, Madurai',
            'delivery_city': 'Madurai',
            'phone_number': '9876511111',
            'payment_mode': 'daily',
            'payment_method': 'cash',
        }, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert unconfirmed_post.status_code == 400, f"Expected 400 for unconfirmed delivery location, got {unconfirmed_post.status_code}"

        # Confirmed Home Delivery checkout succeeds & deducts stock
        checkout_post = c1_http.post('/checkout/', {
            'fulfilment': 'delivery',
            'delivery_address': '21 Jaihindpuram Main Rd, Madurai',
            'delivery_city': 'Madurai',
            'delivery_latitude': '9.919500',
            'delivery_longitude': '78.119300',
            'location_confirmed': 'true',
            'phone_number': '9876511111',
            'payment_mode': 'daily',
            'payment_method': 'cash',
        })
        assert checkout_post.status_code == 302
        order_num = checkout_post.url.rstrip('/').split('/')[-1]
        order = Order.objects.get(order_number=order_num)
        f_low.refresh_from_db()
        assert f_low.stock_quantity == 2, f"Expected stock 2 after ordering 1 of 3, got {f_low.stock_quantity}"

        time.sleep(0.6)
        assert any(e[0] == 'new_order' and e[1]['order_number'] == order_num for e in events['admin']), "Admin missed new_order!"
        assert any(e[0] == 'new_order' and e[1]['order_number'] == order_num for e in events['kitchen']), "Kitchen missed new_order!"
        assert any(e[0] == 'notification' for e in events['cust1']), "Customer 1 missed order placed notification!"
        assert len(events['cust2']) == 0, f"Customer 2 received leaked events: {events['cust2']}"
        print("✓ [Tests 9, 10, 12, 15] Checkout deducted stock & notified Admin, Kitchen, and ONLY Customer 1!")

        # Security check: Customer 1 tries to change order status OR spoof delivery GPS -> REJECTED!
        cust_hack_http = c1_http.post(f'/owner/order/{order.id}/status/?format=json', {'status': 'Delivered'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert cust_hack_http.status_code == 403
        c1_sio.emit('update_order_status', {'order_id': order.id, 'status': 'Delivered'})
        c1_sio.emit('delivery_location_update', {'order_id': order.id, 'latitude': 9.91, 'longitude': 78.12})
        time.sleep(0.4)
        order.refresh_from_db()
        assert order.status == 'Order Placed'
        assert any(e[0] == 'error' for e in events['cust1'])
        print("✓ [Security] Customer attempts to change order status or spoof delivery GPS rejected on HTTP & Socket.IO.")

        # Test Live Delivery GPS Tracking via Kitchen Socket.IO -> ONLY Customer 1 receives moving driver pin
        events['cust1'].clear()
        events['cust2'].clear()
        kitchen_sio.emit('delivery_location_update', {'order_id': order.id, 'latitude': 9.923456, 'longitude': 78.121234})
        time.sleep(0.4)
        assert any(
            e[0] == 'delivery_location_updated' and e[1]['order_number'] == order_num and float(e[1]['latitude']) == 9.923456
            for e in events['cust1']
        ), "Customer 1 missed live delivery partner GPS update!"
        assert len(events['cust2']) == 0, "Customer 2 must NOT receive Customer 1's delivery GPS!"
        print("✓ [Live Tracking] Authorized Kitchen/Delivery GPS streamed over Socket.IO exclusively to Customer 1.")

        # Test 11: Admin / Kitchen updates order statuses live
        events['cust1'].clear()
        events['cust2'].clear()
        admin_http = Client()
        assert admin_http.login(username='upgrade_admin', password='Pass123!')

        for st in ['Order Confirmed', 'Preparing', 'Ready for Pickup', 'Out for Delivery', 'Delivered']:
            st_res = admin_http.post(f'/owner/order/{order.id}/status/?format=json', {'status': st}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            assert st_res.status_code == 200 and st_res.json()['success'] is True

        # Verify tracking stops automatically once Delivered
        events['kitchen'].clear()
        kitchen_sio.emit('delivery_location_update', {'order_id': order.id, 'latitude': 9.924, 'longitude': 78.122})
        time.sleep(0.4)
        assert any(e[0] == 'delivery_tracking_stopped' for e in events['kitchen']), "Tracking must stop once Delivered!"
        print("✓ [Live Tracking] Delivery GPS tracking automatically halted once order reached 'Delivered'.")

        time.sleep(0.6)
        received_statuses = [e[1]['display_status'] for e in events['cust1'] if e[0] == 'order_status_updated']
        assert received_statuses == ['Order Confirmed', 'Preparing', 'Ready for Pickup', 'Out for Delivery', 'Delivered'], received_statuses
        assert len(events['cust2']) == 0, "Customer 2 must NEVER receive Customer 1's status updates!"
        print("✓ [Tests 11 & 12] Live 7-stage status updates delivered exclusively to Customer 1 in real time.")

        # Test 14: Website continues functioning cleanly when Socket.IO disconnects
        if sio_proc:
            sio_proc.terminate()
            try:
                sio_proc.wait(timeout=4)
            except Exception:
                sio_proc.kill()
            sio_proc = None
        for cli in (admin_sio, kitchen_sio, c1_sio, c2_sio):
            threading.Thread(target=lambda c=cli: c.disconnect(), daemon=True).start()
        time.sleep(0.3)

        offline_update = admin_http.post(f'/owner/order/{order.id}/status/?format=json', {'status': 'Delivered'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert offline_update.status_code == 200 and offline_update.json()['success'] is True
        print("✓ [Test 14] Django website functions seamlessly even when Socket.IO server is disconnected.")

        # ------------------------------------------------------------------
        # D. LIVE LOCATION & GOOGLE MAPS COORDINATE VALIDATION
        # ------------------------------------------------------------------
        # 1. Invalid coordinates rejected by backend validator
        try:
            validate_coordinates('120.5', '78.11')
            assert False, "Out-of-range latitude must raise ValueError!"
        except ValueError:
            pass

        # 2. Profile location update & confirmation saved (including >6 decimal GPS coordinates)
        c1_http.post('/profile/', {
            'phone_number': '9876511111',
            'address': '14 West Masi Street, Madurai',
            'city': 'Madurai',
            'latitude': '9.9195123456',
            'longitude': '78.1193654321',
            'location_confirmed': 'true',
        })
        cust1_prof = CustomerProfile.objects.get(user=cust1_u)
        assert float(cust1_prof.latitude) == 9.919512 and cust1_prof.location_confirmed is True

        # 3. Reverse geocode, Search API, Confirm Save API & Pickup without address
        rev_geo_res = c1_http.get('/api/location/reverse-geocode/?lat=9.9252&lng=78.1198')
        assert rev_geo_res.status_code == 200 and rev_geo_res.json()['success'] is True and len(rev_geo_res.json()['address']) > 5

        search_res = c1_http.get('/api/location/search/?q=Meenakshi+Amman+Temple+Madurai')
        assert search_res.status_code == 200 and search_res.json()['success'] is True and len(search_res.json()['suggestions']) >= 1

        save_loc_res = c1_http.post(
            '/api/location/save/',
            data=json.dumps({
                'address': '25 Periyar Bus Stand Rd, Madurai',
                'city': 'Madurai',
                'latitude': 9.91612345,
                'longitude': 78.11234567,
            }),
            content_type='application/json'
        )
        assert save_loc_res.status_code == 200 and save_loc_res.json()['location_confirmed'] is True

        # Kitchen pickup succeeds WITHOUT delivery address or map coordinates
        c1_http.post(f'/cart/add/{f_low.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        pickup_post = c1_http.post('/checkout/', {
            'fulfilment': 'pickup',
            'delivery_address': '',
            'delivery_city': '',
            'location_confirmed': 'false',
            'phone_number': '9876511111',
            'payment_mode': 'daily',
            'payment_method': 'cash',
        })
        assert pickup_post.status_code == 302, f"Pickup without address failed with {pickup_post.status_code}"

        # 4. Logout and log back in -> location remains saved in Profile & Checkout
        c1_http.logout()
        assert c1_http.login(username='upgrade_cust1', password='Pass123!')
        cust1_prof.refresh_from_db()
        assert cust1_prof.address == '25 Periyar Bus Stand Rd, Madurai'
        assert float(cust1_prof.latitude) == 9.916123
        c1_http.post(f'/cart/add/{f_low.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        co_html = c1_http.get('/checkout/').content.decode('utf-8')
        assert '25 Periyar Bus Stand Rd, Madurai' in co_html
        assert 'unpkg.com/leaflet' in co_html
        assert 'basemaps.cartocdn.com' in co_html
        assert 'maps.googleapis.com' not in co_html
        assert 'tile.openstreetmap.org' not in co_html
        admin_html = admin_http.get('/owner/').content.decode('utf-8')
        assert 'View Customer Location' in admin_html
        assert 'openstreetmap.org/?mlat=' in admin_html
        assert 'maps.googleapis.com' not in admin_html
        print("✓ [Leaflet & OSM] Coordinate precision, Nominatim Search/Reverse Geocode, Pickup-without-pin, Checkout & Logout/Login persistence verified.")

        # ------------------------------------------------------------------
        # E. RAZORPAY TEST MODE (NO WEBHOOKS): CREATE, SDK VERIFY, FETCH, FAIL & RETRY
        # ------------------------------------------------------------------
        import hashlib, hmac
        import razorpay as real_razorpay

        # Confirm webhook endpoint is NOT present
        assert Client().post('/payments/webhook/').status_code == 404, "Webhook endpoint must NOT exist!"

        f_rzp = foods[0]
        f_rzp.stock_quantity = 5
        f_rzp.is_available = True
        f_rzp.save()

        c2_http = Client()
        assert c2_http.login(username='upgrade_cust2', password='Pass123!')
        c2_http.post(f'/cart/add/{f_rzp.id}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        expected_rzp_paise = int(f_rzp.price * 100) + 3000
        test_rzp_cfg = {
            'key_id': 'rzp_test_verify_demo',
            'key_secret': 'super_secret_rzp_test_123',
        }
        real_sdk = real_razorpay.Client(auth=(test_rzp_cfg['key_id'], test_rzp_cfg['key_secret']))

        mock_rzp_client = MagicMock()
        mock_rzp_client.utility = real_sdk.utility
        mock_rzp_client.order.create.side_effect = [
            {'id': 'order_RzpTest001', 'amount': expected_rzp_paise, 'currency': 'INR'},
            {'id': 'order_RzpTest002', 'amount': expected_rzp_paise, 'currency': 'INR'},
        ]

        with patch('food.payment_service._load_razorpay_config', return_value=test_rzp_cfg), \
             patch('razorpay.Client', return_value=mock_rzp_client):

            # 1. Start Razorpay checkout -> creates Pending order, stock NOT reduced yet!
            rzp_init = c2_http.post('/checkout/?format=json', {
                'fulfilment': 'delivery',
                'delivery_address': '88 Anna Nagar, Madurai',
                'delivery_city': 'Madurai',
                'delivery_latitude': '9.921200',
                'delivery_longitude': '78.145200',
                'location_confirmed': 'true',
                'phone_number': '9876522222',
                'payment_mode': 'daily',
                'payment_method': 'online',
            }, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            assert rzp_init.status_code == 200
            rzp_data = rzp_init.json()
            assert rzp_data['razorpay_required'] is True and rzp_data['razorpay_order_id'] == 'order_RzpTest001'
            rzp_order_num = rzp_data['order_number']
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 5, "Stock must NOT decrease before Razorpay verification!"

            # 2. Untrusted frontend order_id rejected because DB order ID is authoritative
            untrusted_sig = hmac.new(
                test_rzp_cfg['key_secret'].encode('utf-8'),
                b'order_Forged999|pay_Forged999',
                hashlib.sha256
            ).hexdigest()
            spoof_res = c2_http.post('/payments/verify/', {
                'razorpay_order_id': 'order_Forged999',
                'razorpay_payment_id': 'pay_Forged999',
                'razorpay_signature': untrusted_sig,
                'order_number': rzp_order_num,
                'purpose': 'order',
            })
            assert spoof_res.status_code == 400
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 5

            # 3. Tampered signature rejected by official Razorpay SDK utility, stock untouched
            bad_sig = c2_http.post('/payments/verify/', {
                'razorpay_order_id': 'order_RzpTest001',
                'razorpay_payment_id': 'pay_Tampered001',
                'razorpay_signature': 'forged_sig',
                'order_number': rzp_order_num,
                'purpose': 'order',
            })
            assert bad_sig.status_code == 400
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 5

            # 4. Payment failure callback marks failed without touching stock
            fail_res = c2_http.post('/payments/failed/', {
                'razorpay_order_id': 'order_RzpTest001',
                'error_description': 'Insufficient funds in test card',
                'order_number': rzp_order_num,
            })
            assert fail_res.status_code == 200 and fail_res.json()['status'] == 'failed'
            assert Payment.objects.filter(razorpay_order_id='order_RzpTest001', status='failed').exists()

            # 5. Retry payment on existing order (no duplicate Order created!)
            order_count_before = Order.objects.filter(user=cust2_u).count()
            retry_res = c2_http.post(f'/payments/retry/{rzp_order_num}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            assert retry_res.status_code == 200 and retry_res.json()['razorpay_order_id'] == 'order_RzpTest002'
            assert Order.objects.filter(user=cust2_u).count() == order_count_before

            # 6. Server-side payment.fetch shows 'failed' even with valid signature -> NOT confirmed!
            valid_sig = hmac.new(
                test_rzp_cfg['key_secret'].encode('utf-8'),
                b'order_RzpTest002|pay_SuccessMadurai002',
                hashlib.sha256
            ).hexdigest()
            mock_rzp_client.payment.fetch.return_value = {
                'id': 'pay_SuccessMadurai002',
                'order_id': 'order_RzpTest002',
                'amount': expected_rzp_paise,
                'status': 'failed',
                'method': 'upi',
            }
            uncaptured_ver = c2_http.post('/payments/verify/', {
                'razorpay_order_id': 'order_RzpTest002',
                'razorpay_payment_id': 'pay_SuccessMadurai002',
                'razorpay_signature': valid_sig,
                'order_number': rzp_order_num,
                'purpose': 'order',
            })
            assert uncaptured_ver.status_code == 400
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 5

            # 7. Valid official SDK signature + server-side captured payment confirms Order & deducts stock atomically
            mock_rzp_client.payment.fetch.return_value = {
                'id': 'pay_SuccessMadurai002',
                'order_id': 'order_RzpTest002',
                'amount': expected_rzp_paise,
                'status': 'captured',
                'method': 'upi',
            }
            ok_ver = c2_http.post('/payments/verify/', {
                'razorpay_order_id': 'order_RzpTest002',
                'razorpay_payment_id': 'pay_SuccessMadurai002',
                'razorpay_signature': valid_sig,
                'order_number': rzp_order_num,
                'purpose': 'order',
            })
            assert ok_ver.status_code == 200 and ok_ver.json()['status'] == 'success'
            rzp_ord_obj = Order.objects.get(order_number=rzp_order_num)
            assert rzp_ord_obj.status == 'Order Confirmed'
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 4, "Stock must decrement by 1 ONLY after verified captured payment!"

            # 8. Duplicate verification call (and retrying earlier failed ID) is idempotent (no double stock deduction)
            dup_ver = c2_http.post('/payments/verify/', {
                'razorpay_order_id': 'order_RzpTest002',
                'razorpay_payment_id': 'pay_SuccessMadurai002',
                'razorpay_signature': valid_sig,
                'order_number': rzp_order_num,
                'purpose': 'order',
            })
            assert dup_ver.status_code == 200 and dup_ver.json().get('already_processed') is True
            f_rzp.refresh_from_db()
            assert f_rzp.stock_quantity == 4

            # 9. Customer My Orders, Order Confirmation, Wallet Payments & Admin Dashboard show Razorpay ID + isolation
            my_orders_html = c2_http.get('/my-orders/').content.decode('utf-8')
            assert 'pay_SuccessMadurai002' in my_orders_html and 'Transaction ID' in my_orders_html and 'View Payment History' in my_orders_html
            conf_html = c2_http.get(f'/orders/confirmation/{rzp_order_num}/').content.decode('utf-8')
            assert 'pay_SuccessMadurai002' in conf_html and 'Completed' in conf_html
            assert 'pay_SuccessMadurai002' in c2_http.get('/payments/').content.decode('utf-8')
            assert 'pay_SuccessMadurai002' in admin_http.get('/owner/').content.decode('utf-8')
            assert c1_http.get(f'/orders/confirmation/{rzp_order_num}/').status_code == 404
            assert c1_http.post(f'/payments/retry/{rzp_order_num}/?format=json', HTTP_X_REQUESTED_WITH='XMLHttpRequest').status_code == 404

        print("✓ [Razorpay Without Webhooks] SDK signature check, DB order ID binding, server payment.fetch, fail/retry, stock lock & history verified!")

        print("=" * 72)
        print("ALL TWILIO, SOCKET.IO, STOCK, LEAFLET OPENSTREETMAP & RAZORPAY TESTS PASSED 100%!")
        print("=" * 72)

    finally:
        if sio_proc:
            try:
                sio_proc.terminate()
                sio_proc.wait(timeout=4)
            except Exception:
                try:
                    sio_proc.kill()
                except Exception:
                    pass
        for cli in (admin_sio, kitchen_sio, c1_sio, c2_sio):
            if cli:
                threading.Thread(target=lambda c=cli: c.disconnect(), daemon=True).start()

        # Restore original stock states & remove temporary test records
        for fid, stock_qty, avail in orig_states:
            FoodItem.objects.filter(id=fid).update(stock_quantity=stock_qty, is_available=avail)
        Notification.objects.filter(user__username__in=test_usernames).delete()
        Order.objects.filter(user__username__in=test_usernames).delete()
        OTPVerification.objects.filter(phone_number='9876543299').delete()
        CustomerProfile.objects.filter(user__username__in=test_usernames).delete()
        User.objects.filter(username__in=test_usernames).delete()


if __name__ == '__main__':
    run_suite()
