from django.conf import settings
from .models import Notification
from .realtime_service import generate_socket_token, get_user_roles


def realtime_context(request):
    """
    Provides authenticated Socket.IO connection details and unread notification counts
    across all templates while preserving full CSRF & user isolation.
    """
    if request.user.is_authenticated:
        unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        recent_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:12]
        roles = get_user_roles(request.user)
        return {
            'SOCKETIO_SERVER_URL': getattr(settings, 'SOCKETIO_SERVER_URL', 'http://127.0.0.1:8001'),
            'GOOGLE_MAPS_API_KEY': getattr(settings, 'GOOGLE_MAPS_API_KEY', ''),
            'socket_token': generate_socket_token(request.user),
            'unread_notifications_count': unread_count,
            'recent_notifications': recent_notifications,
            'user_roles': roles,
            'is_kitchen_staff': 'kitchen' in roles,
            'is_admin_staff': 'admin' in roles,
        }
    return {
        'SOCKETIO_SERVER_URL': getattr(settings, 'SOCKETIO_SERVER_URL', 'http://127.0.0.1:8001'),
        'GOOGLE_MAPS_API_KEY': getattr(settings, 'GOOGLE_MAPS_API_KEY', ''),
        'socket_token': '',
        'unread_notifications_count': 0,
        'recent_notifications': [],
        'user_roles': [],
        'is_kitchen_staff': False,
        'is_admin_staff': False,
    }
