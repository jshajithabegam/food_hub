"""
FoodieHub – Taste of Madurai
Real-Time Python Socket.IO Server (Authenticated & Role-Isolated).

Run alongside Django:
    python socketio_server.py
"""
import hmac
import logging
import os
import sys
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

import socketio
from aiohttp import web
from asgiref.sync import sync_to_async

# Setup Django environment
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')

import django
django.setup()

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db import close_old_connections, transaction
from django.utils import timezone

from food.models import FoodItem, Order
from food.forms import validate_coordinates
from food.realtime_service import (
    get_user_roles,
    notify_order_cancelled,
    notify_order_status_updated,
    serialize_order_payload,
    verify_socket_token,
)

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s %(name)s: %(message)s',
)
logger = logging.getLogger('foodiehub.socketio')

ALLOWED_ORIGINS = getattr(
    settings,
    'ALLOWED_CORS_ORIGINS',
    ['http://127.0.0.1:8000', 'http://localhost:8000'],
)

sio = socketio.AsyncServer(
    async_mode='aiohttp',
    cors_allowed_origins=ALLOWED_ORIGINS,
    logger=False,
    engineio_logger=False,
)

app = web.Application()
sio.attach(app)


@sync_to_async
def _authenticate_connection(token, session_key):
    """
    Authenticates Socket.IO client using signed Django token or Django session cookie.
    Returns (user_dict, roles) or (None, []).
    """
    close_old_connections()
    user = None
    if token:
        user = verify_socket_token(token)

    if user is None and session_key:
        try:
            session = Session.objects.filter(
                session_key=session_key,
                expire_date__gte=timezone.now(),
            ).first()
            if session:
                data = session.get_decoded()
                uid = data.get('_auth_user_id')
                if uid:
                    user = User.objects.filter(id=int(uid), is_active=True).first()
        except Exception:
            user = None

    if user is None:
        return None, []

    roles = get_user_roles(user)
    return {
        'user_id': user.id,
        'username': user.username,
        'roles': roles,
    }, roles


@sync_to_async
def _update_order_status_from_socket(user_id, roles, order_id, new_status):
    """
    Validates backend permissions and updates order status in SQLite cleanly.
    """
    close_old_connections()
    if 'admin' not in roles and 'kitchen' not in roles:
        return {'success': False, 'error': 'Permission denied. Only authorized kitchen/admin staff can update orders.'}

    valid_statuses = [
        'Order Placed', 'Order Confirmed', 'Preparing', 'Ready for Pickup',
        'Out for Delivery', 'Delivered', 'Cancelled',
        'Pending', 'Confirmed',
    ]
    if new_status not in valid_statuses:
        return {'success': False, 'error': f"Invalid order status '{new_status}'."}

    order = Order.objects.select_related('user').filter(id=order_id).first()
    if not order:
        return {'success': False, 'error': 'Order not found.'}

    with transaction.atomic():
        old_status = order.status
        order.status = new_status
        order.save()

        if new_status == 'Cancelled' and old_status != 'Cancelled':
            for item in order.items.select_related('food_item'):
                if item.food_item:
                    locked_food = FoodItem.objects.select_for_update().filter(id=item.food_item_id).first()
                    if locked_food:
                        locked_food.stock_quantity += item.quantity
                        if locked_food.stock_quantity > 0:
                            locked_food.is_available = True
                        locked_food.save(update_fields=['stock_quantity', 'is_available', 'updated_at'])

    payload = serialize_order_payload(order)
    # Create DB notification for the customer (and kitchen/admin if applicable)
    if new_status == 'Cancelled':
        # Only create DB records without recursive HTTP call loop, then emit locally
        from food.models import Notification
        cust_notif = Notification.objects.create(
            user=order.user,
            role='customer',
            event_type='order_cancelled',
            title=f"Order #{order.order_number} Cancelled",
            message="Your order has been cancelled.",
            order=order,
            link="/my-orders/",
        )
        from food.realtime_service import serialize_notification
        notif_payload = serialize_notification(cust_notif)
    else:
        from food.models import Notification
        from food.realtime_service import serialize_notification
        cust_notif = Notification.objects.create(
            user=order.user,
            role='customer',
            event_type='order_status',
            title=f"Order #{order.order_number}: {order.display_status}",
            message=f"Your order #{order.order_number} is now '{order.display_status}'.",
            order=order,
            link=f"/orders/confirmation/{order.order_number}/",
        )
        notif_payload = serialize_notification(cust_notif)

    return {
        'success': True,
        'order': payload,
        'notification': notif_payload,
    }


@sio.event
async def connect(sid, environ, auth):
    """
    Authenticates every incoming Socket.IO connection and assigns strictly authorized rooms.
    Unauthorized connections are rejected immediately.
    """
    token = None
    if isinstance(auth, dict):
        token = auth.get('token')

    if not token:
        qs = parse_qs(environ.get('QUERY_STRING', ''))
        token_list = qs.get('token')
        if token_list:
            token = token_list[0]

    session_key = None
    cookie_header = environ.get('HTTP_COOKIE', '')
    if cookie_header:
        cookie = SimpleCookie()
        cookie.load(cookie_header)
        session_cookie_name = getattr(settings, 'SESSION_COOKIE_NAME', 'sessionid')
        if session_cookie_name in cookie:
            session_key = cookie[session_cookie_name].value

    user_info, roles = await _authenticate_connection(token, session_key)
    if not user_info:
        logger.warning("Rejected unauthorized Socket.IO connection attempt (sid=%s)", sid)
        return False

    await sio.save_session(sid, user_info)

    # Strictly assign authorized rooms based on backend database roles
    user_room = f"user_{user_info['user_id']}"
    await sio.enter_room(sid, user_room)
    await sio.enter_room(sid, 'customers')

    assigned_rooms = [user_room, 'customers']
    if 'kitchen' in roles:
        await sio.enter_room(sid, 'kitchen')
        assigned_rooms.append('kitchen')
    if 'admin' in roles:
        await sio.enter_room(sid, 'admins')
        assigned_rooms.append('admins')

    logger.info(
        "Socket.IO connected: user=%s rooms=%s sid=%s",
        user_info['username'],
        assigned_rooms,
        sid,
    )
    await sio.emit('authenticated', {
        'username': user_info['username'],
        'roles': roles,
        'rooms': assigned_rooms,
    }, to=sid)


@sio.event
async def disconnect(sid):
    session = await sio.get_session(sid)
    if session:
        logger.info("Socket.IO disconnected: user=%s sid=%s", session.get('username'), sid)


@sio.event
async def join_room(sid, data):
    """Prevents clients from arbitrarily joining unauthorized rooms."""
    session = await sio.get_session(sid)
    if not session:
        await sio.emit('error', {'error': 'Unauthorized'}, to=sid)
        return

    requested = str((data or {}).get('room', ''))
    roles = session.get('roles', [])
    allowed = {f"user_{session['user_id']}", 'customers'}
    if 'kitchen' in roles:
        allowed.add('kitchen')
    if 'admin' in roles:
        allowed.add('admins')

    if requested not in allowed:
        logger.warning("Blocked unauthorized room join '%s' by user=%s", requested, session.get('username'))
        await sio.emit('error', {'error': f"Unauthorized room access: '{requested}'."}, to=sid)
        return

    await sio.enter_room(sid, requested)


@sio.event
async def update_order_status(sid, data):
    """
    Handles order status update requests sent over Socket.IO.
    Strictly verifies user is Admin or Kitchen Staff before modifying SQLite.
    """
    session = await sio.get_session(sid)
    if not session:
        await sio.emit('error', {'error': 'Unauthorized connection.'}, to=sid)
        return

    if not isinstance(data, dict):
        await sio.emit('error', {'error': 'Invalid payload.'}, to=sid)
        return

    order_id = data.get('order_id')
    new_status = str(data.get('status', '')).strip()
    if not order_id or not new_status:
        await sio.emit('error', {'error': 'order_id and status are required.'}, to=sid)
        return

    res = await _update_order_status_from_socket(
        session['user_id'],
        session.get('roles', []),
        int(order_id),
        new_status,
    )
    if not res.get('success'):
        await sio.emit('error', {'error': res.get('error', 'Update failed.')}, to=sid)
        return

    order_payload = res['order']
    notif_payload = res['notification']
    target_user_room = f"user_{order_payload['user_id']}"

    await sio.emit('order_status_updated', order_payload, room=target_user_room)
    await sio.emit('order_status_updated', order_payload, room='admins')
    await sio.emit('order_status_updated', order_payload, room='kitchen')
    await sio.emit('notification', notif_payload, room=target_user_room)


@sync_to_async
def _validate_delivery_tracking_target(roles, order_id, lat_raw, lng_raw):
    close_old_connections()
    if 'admin' not in roles and 'kitchen' not in roles:
        return {'success': False, 'error': 'Permission denied. Only authorized delivery/kitchen/admin staff can share delivery GPS.'}
    try:
        lat, lng = validate_coordinates(lat_raw, lng_raw)
        if lat is None or lng is None:
            return {'success': False, 'error': 'Invalid coordinates.'}
    except ValueError as err:
        return {'success': False, 'error': str(err)}

    order = Order.objects.filter(id=order_id).first()
    if not order:
        return {'success': False, 'error': 'Order not found.'}
    if order.status in ('Delivered', 'Cancelled'):
        return {'success': False, 'error': f"Live tracking stopped: Order #{order.order_number} is {order.status}.", 'stop': True}

    return {
        'success': True,
        'order_number': order.order_number,
        'user_id': order.user_id,
        'latitude': lat,
        'longitude': lng,
    }


@sio.event
async def delivery_location_update(sid, data):
    """
    Receives real-time GPS coordinates from an authorized delivery/kitchen/admin staff
    device during an active delivery and broadcasts ONLY to the owning customer + admin/kitchen.
    """
    session = await sio.get_session(sid)
    if not session:
        await sio.emit('error', {'error': 'Unauthorized connection.'}, to=sid)
        return
    if not isinstance(data, dict):
        return

    order_id = data.get('order_id')
    if not order_id:
        return

    res = await _validate_delivery_tracking_target(
        session.get('roles', []),
        int(order_id),
        data.get('latitude'),
        data.get('longitude'),
    )
    if not res.get('success'):
        await sio.emit('delivery_tracking_stopped' if res.get('stop') else 'error', res, to=sid)
        return

    payload = {
        'order_id': int(order_id),
        'order_number': res['order_number'],
        'latitude': res['latitude'],
        'longitude': res['longitude'],
        'updated_by': session.get('username'),
        'timestamp': timezone.localtime(timezone.now()).strftime('%I:%M:%S %p'),
    }
    target_user_room = f"user_{res['user_id']}"
    await sio.emit('delivery_location_updated', payload, room=target_user_room)
    await sio.emit('delivery_location_updated', payload, room='admins')
    await sio.emit('delivery_location_updated', payload, room='kitchen')


async def internal_emit_handler(request):
    """
    Internal HTTP endpoint called by Django views to broadcast verified DB events
    to authorized Socket.IO rooms.
    """
    expected_secret = getattr(settings, 'SOCKETIO_INTERNAL_SECRET', '')
    provided_secret = request.headers.get('X-Socket-Secret', '')

    if not expected_secret or not hmac.compare_digest(provided_secret, expected_secret):
        return web.json_response({'error': 'Forbidden'}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({'error': 'Invalid JSON'}, status=400)

    event_name = body.get('event')
    rooms = body.get('rooms', [])
    payload = body.get('payload', {})

    if not event_name or not isinstance(rooms, list):
        return web.json_response({'error': 'Invalid event or rooms'}, status=400)

    for room in rooms:
        if room:
            await sio.emit(event_name, payload, room=str(room))

    return web.json_response({'status': 'emitted', 'event': event_name, 'rooms': rooms})


async def health_handler(request):
    return web.json_response({'status': 'ok', 'service': 'foodiehub-socketio'})


app.router.add_post('/internal/emit', internal_emit_handler)
app.router.add_get('/health', health_handler)


if __name__ == '__main__':
    host = os.getenv('SOCKETIO_HOST', '127.0.0.1')
    port = int(os.getenv('SOCKETIO_PORT', '8001'))
    logger.info("Starting FoodieHub Socket.IO Server on http://%s:%s", host, port)
    web.run_app(app, host=host, port=port, print=None)
