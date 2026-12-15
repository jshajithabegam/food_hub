import logging
import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.db.models import Q
from django.utils import timezone
from .models import Notification

logger = logging.getLogger(__name__)
SOCKET_SIGNER = TimestampSigner(salt='foodiehub-socket-auth')


def generate_socket_token(user):
    """Generates a short-lived signed token for authenticating Socket.IO connections."""
    if not user or not user.is_authenticated:
        return ''
    return SOCKET_SIGNER.sign(str(user.id))


def verify_socket_token(token, max_age=43200):
    """Verifies a Socket.IO authentication token and returns the User or None."""
    if not token:
        return None
    try:
        user_id = SOCKET_SIGNER.unsign(token, max_age=max_age)
        return User.objects.filter(id=int(user_id), is_active=True).first()
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return None


def get_user_roles(user):
    """Determines authorized Socket.IO roles strictly from Django DB permissions."""
    if not user or not user.is_authenticated:
        return []
    roles = ['customer']
    in_kitchen_group = user.groups.filter(name='Kitchen').exists()
    if in_kitchen_group or user.is_staff or user.is_superuser:
        roles.append('kitchen')
    if user.is_staff or user.is_superuser:
        roles.append('admin')
    return roles


def serialize_order_payload(order):
    """Builds a safe JSON-serializable order dictionary for Socket.IO events."""
    items_list = [
        {
            'name': item.food_name,
            'quantity': item.quantity,
            'unit_price': float(item.unit_price),
            'subtotal': float(item.subtotal),
        }
        for item in order.items.all()
    ]
    items_summary = ", ".join(f"{i['name']} x {i['quantity']}" for i in items_list)
    return {
        'order_id': order.id,
        'order_number': order.order_number,
        'user_id': order.user_id,
        'customer_name': order.user.username,
        'phone_number': order.phone_number,
        'fulfilment': order.fulfilment,
        'fulfilment_display': order.get_fulfilment_display(),
        'delivery_address': order.delivery_address or 'Kitchen Pickup',
        'delivery_city': order.delivery_city or 'Madurai',
        'delivery_latitude': float(order.delivery_latitude) if order.delivery_latitude is not None else None,
        'delivery_longitude': float(order.delivery_longitude) if order.delivery_longitude is not None else None,
        'location_confirmed': bool(order.location_confirmed),
        'payment_mode': order.payment_mode,
        'payment_mode_display': order.get_payment_mode_display(),
        'payment_method': order.payment_method,
        'status': order.status,
        'display_status': order.display_status,
        'step_index': order.status_step_index,
        'total_amount': float(order.total_amount),
        'subtotal': float(order.subtotal),
        'delivery_fee': float(order.delivery_fee),
        'order_date': str(order.order_date),
        'created_at': timezone.localtime(order.created_at).strftime('%d %b %Y, %I:%M %p') if order.created_at else '',
        'items': items_list,
        'items_summary': items_summary,
    }


def serialize_notification(notif):
    return {
        'id': notif.id,
        'role': notif.role,
        'event_type': notif.event_type,
        'title': notif.title,
        'message': notif.message,
        'link': notif.link,
        'is_read': notif.is_read,
        'order_number': notif.order.order_number if notif.order else None,
        'created_at': timezone.localtime(notif.created_at).strftime('%d %b, %I:%M %p') if notif.created_at else 'Just now',
    }


def emit_to_socketio(event_name, rooms, payload):
    """
    Sends an authenticated internal event to the Python Socket.IO server.
    Fails gracefully if the Socket.IO server is disconnected so Django views keep working.
    """
    server_url = getattr(settings, 'SOCKETIO_SERVER_URL', 'http://127.0.0.1:8001').rstrip('/')
    secret = getattr(settings, 'SOCKETIO_INTERNAL_SECRET', '')
    if not server_url or not secret:
        return False

    try:
        res = requests.post(
            f"{server_url}/internal/emit",
            json={
                'event': event_name,
                'rooms': rooms,
                'payload': payload,
            },
            headers={'X-Socket-Secret': secret},
            timeout=1.5,
        )
        return res.status_code == 200
    except Exception as exc:
        logger.debug(f"Socket.IO server unavailable for event '{event_name}': {exc}")
        return False


def _create_role_notifications(users_qs, role, event_type, title, message, order=None, link=''):
    created = []
    for u in users_qs:
        notif = Notification.objects.create(
            user=u,
            role=role,
            event_type=event_type,
            title=title,
            message=message,
            order=order,
            link=link,
        )
        created.append(notif)
    return created


def notify_order_placed(order):
    """
    Creates persistent SQLite notifications and emits Socket.IO real-time events
    when a customer places a new order.
    """
    order_payload = serialize_order_payload(order)

    # 1. Customer notification
    cust_notif = Notification.objects.create(
        user=order.user,
        role='customer',
        event_type='order_placed',
        title=f"Order #{order.order_number} Placed!",
        message=f"Order placed successfully (₹{order.total_amount:.0f}). Our Madurai kitchen has received your order.",
        order=order,
        link=f"/orders/confirmation/{order.order_number}/",
    )
    emit_to_socketio('notification', [f"user_{order.user_id}"], serialize_notification(cust_notif))

    # 2. Admin notification (to staff/superusers)
    admin_users = User.objects.filter(is_active=True).filter(Q(is_staff=True) | Q(is_superuser=True)).distinct()
    admin_notifs = _create_role_notifications(
        admin_users,
        role='admin',
        event_type='new_order',
        title=f"New Order Received: #{order.order_number}",
        message=f"{order.user.username} ordered {order_payload['items_summary']} (₹{order.total_amount:.0f}, {order.get_fulfilment_display()}).",
        order=order,
        link="/owner/",
    )

    # 3. Kitchen notification (to Kitchen group + staff, avoid double emitting to same user if only one role listener needed)
    kitchen_users = User.objects.filter(is_active=True).filter(
        Q(groups__name='Kitchen') | Q(is_staff=True) | Q(is_superuser=True)
    ).distinct()
    kitchen_notifs = _create_role_notifications(
        kitchen_users,
        role='kitchen',
        event_type='new_order',
        title=f"New Kitchen Ticket: #{order.order_number}",
        message=f"Prepare: {order_payload['items_summary']} ({order.get_fulfilment_display()}).",
        order=order,
        link="/kitchen/",
    )

    # Emit live order event to admin and kitchen dashboards
    emit_to_socketio('new_order', ['admins', 'kitchen'], order_payload)
    if admin_notifs:
        emit_to_socketio('notification', ['admins'], serialize_notification(admin_notifs[0]))
    if kitchen_notifs:
        emit_to_socketio('notification', ['kitchen'], serialize_notification(kitchen_notifs[0]))


def notify_order_status_updated(order):
    """
    Creates SQLite notifications and emits Socket.IO events when order status changes.
    Only sends customer status & notification to the owning customer's room.
    """
    status_label = order.display_status
    order_payload = serialize_order_payload(order)

    customer_copy = {
        'Order Placed': (f"Order #{order.order_number} Placed", "Your order has been placed successfully."),
        'Order Confirmed': (f"Order #{order.order_number} Confirmed", "Our Madurai kitchen has confirmed your order!"),
        'Preparing': (f"Preparing Order #{order.order_number}", "Food preparation started! Our chefs are cooking your meal fresh."),
        'Ready for Pickup': (f"Order #{order.order_number} Ready", "Your order is packed and ready for pickup / dispatch!"),
        'Out for Delivery': (f"Order #{order.order_number} Out for Delivery", "Our delivery partner is on the way to your doorstep!"),
        'Delivered': (f"Order #{order.order_number} Delivered", "Order delivered! Enjoy your meal and feel free to rate & review."),
        'Cancelled': (f"Order #{order.order_number} Cancelled", "Your order has been cancelled."),
    }
    title, msg = customer_copy.get(status_label, (f"Order #{order.order_number}: {status_label}", f"Order status updated to {status_label}."))

    cust_notif = Notification.objects.create(
        user=order.user,
        role='customer',
        event_type='order_status',
        title=title,
        message=msg,
        order=order,
        link=f"/orders/confirmation/{order.order_number}/",
    )

    # Kitchen notifications for preparation & pickup milestones
    if status_label in ('Order Confirmed', 'Ready for Pickup'):
        kitchen_users = User.objects.filter(is_active=True).filter(
            Q(groups__name='Kitchen') | Q(is_staff=True) | Q(is_superuser=True)
        ).distinct()
        k_title = f"Preparation Required: #{order.order_number}" if status_label == 'Order Confirmed' else f"Ready for Pickup: #{order.order_number}"
        k_msg = f"Order #{order.order_number} ({order_payload['items_summary']}) is now '{status_label}'."
        k_notifs = _create_role_notifications(
            kitchen_users,
            role='kitchen',
            event_type='kitchen_status',
            title=k_title,
            message=k_msg,
            order=order,
            link="/kitchen/",
        )
        if k_notifs:
            emit_to_socketio('notification', ['kitchen'], serialize_notification(k_notifs[0]))

    # Broadcast status change to owning customer + admin + kitchen
    emit_to_socketio('order_status_updated', [f"user_{order.user_id}", 'admins', 'kitchen'], order_payload)
    emit_to_socketio('notification', [f"user_{order.user_id}"], serialize_notification(cust_notif))


def notify_order_cancelled(order, by_customer=True):
    """Notifies admin, kitchen, and customer when an order is cancelled."""
    order_payload = serialize_order_payload(order)

    cust_notif = Notification.objects.create(
        user=order.user,
        role='customer',
        event_type='order_cancelled',
        title=f"Order #{order.order_number} Cancelled",
        message="Your order has been cancelled and any eligible wallet/meal credits have been refunded.",
        order=order,
        link="/my-orders/",
    )

    admin_users = User.objects.filter(is_active=True).filter(Q(is_staff=True) | Q(is_superuser=True)).distinct()
    admin_notifs = _create_role_notifications(
        admin_users,
        role='admin',
        event_type='order_cancelled',
        title=f"Order Cancelled: #{order.order_number}",
        message=f"Customer {order.user.username} cancelled Order #{order.order_number} (₹{order.total_amount:.0f})." if by_customer else f"Order #{order.order_number} marked Cancelled.",
        order=order,
        link="/owner/",
    )

    kitchen_users = User.objects.filter(is_active=True).filter(
        Q(groups__name='Kitchen') | Q(is_staff=True) | Q(is_superuser=True)
    ).distinct()
    kitchen_notifs = _create_role_notifications(
        kitchen_users,
        role='kitchen',
        event_type='order_cancelled',
        title=f"Cancelled Ticket: #{order.order_number}",
        message=f"Stop preparation for Order #{order.order_number} — order cancelled.",
        order=order,
        link="/kitchen/",
    )

    emit_to_socketio('order_status_updated', [f"user_{order.user_id}", 'admins', 'kitchen'], order_payload)
    emit_to_socketio('notification', [f"user_{order.user_id}"], serialize_notification(cust_notif))
    if admin_notifs:
        emit_to_socketio('notification', ['admins'], serialize_notification(admin_notifs[0]))
    if kitchen_notifs:
        emit_to_socketio('notification', ['kitchen'], serialize_notification(kitchen_notifs[0]))


def notify_new_customer_registration(user, phone_number):
    """Notifies admins in real time when a new customer completes verified registration."""
    admin_users = User.objects.filter(is_active=True).filter(Q(is_staff=True) | Q(is_superuser=True)).distinct()
    notifs = _create_role_notifications(
        admin_users,
        role='admin',
        event_type='new_registration',
        title=f"New Customer Registered: {user.username}",
        message=f"{user.username} verified mobile +91 {phone_number} and joined FoodieHub.",
        link="/owner/",
    )
    if notifs:
        emit_to_socketio('notification', ['admins'], serialize_notification(notifs[0]))


def emit_stock_updated(food_item):
    """Broadcasts updated stock level to connected dashboards."""
    emit_to_socketio('stock_updated', ['admins', 'kitchen', 'customers'], {
        'food_id': food_item.id,
        'name': food_item.name,
        'stock_quantity': food_item.stock_quantity,
        'available_stock': food_item.available_stock,
        'is_available': food_item.is_available,
        'is_low_stock': food_item.is_low_stock,
        'is_out_of_stock': food_item.is_out_of_stock,
    })
