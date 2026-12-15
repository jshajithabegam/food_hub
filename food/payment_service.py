"""
FoodieHub – Taste of Madurai
Secure Razorpay Payment Gateway & Credit Management Service.

Handles:
- Official Razorpay order creation using environment credentials.
- Official Razorpay SDK cryptographic signature verification and server-side payment status checks.
- Atomic wallet credit/debit ledger with row locking.
- Server-side calculation of customer payment history and pending settlements.
"""

import logging
import os
import random
from decimal import Decimal

from django.conf import settings
from django.db import transaction

from .models import CreditTransaction, CustomerProfile, Order, Payment

logger = logging.getLogger(__name__)

try:
    import razorpay
    RAZORPAY_AVAILABLE = True
except ImportError:
    RAZORPAY_AVAILABLE = False


def _load_razorpay_config():
    """Loads Razorpay credentials securely from settings / os.environ / .env without logging secrets."""
    env_vars = {}
    base_dir = getattr(settings, 'BASE_DIR', None)
    if base_dir:
        env_file = os.path.join(str(base_dir), '.env')
        if os.path.exists(env_file):
            try:
                with open(env_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith('#') and '=' in line:
                            k, v = line.split('=', 1)
                            env_vars[k.strip()] = v.strip().strip("'").strip('"')
            except Exception:
                pass

    key_id = (
        getattr(settings, 'RAZORPAY_KEY_ID', '')
        or os.environ.get('RAZORPAY_KEY_ID', '')
        or env_vars.get('RAZORPAY_KEY_ID', '')
    ).strip()
    key_secret = (
        getattr(settings, 'RAZORPAY_KEY_SECRET', '')
        or os.environ.get('RAZORPAY_KEY_SECRET', '')
        or env_vars.get('RAZORPAY_KEY_SECRET', '')
    ).strip()
    return {
        'key_id': key_id,
        'key_secret': key_secret,
    }


def get_razorpay_client():
    """Initializes and returns an authenticated Razorpay Client instance."""
    cfg = _load_razorpay_config()
    if RAZORPAY_AVAILABLE and cfg['key_id'] and cfg['key_secret']:
        return razorpay.Client(auth=(cfg['key_id'], cfg['key_secret'])), cfg['key_id']
    return None, cfg['key_id']


def create_razorpay_order(amount_in_inr, receipt_id, notes=None):
    """
    Creates an official Razorpay Order via Razorpay Orders API.
    Never returns dummy success orders when keys are missing or invalid.
    """
    amount_dec = Decimal(str(amount_in_inr))
    if amount_dec <= Decimal('0.00'):
        return {
            'success': False,
            'error': 'Order amount must be greater than zero for Razorpay payment.',
        }

    amount_paise = int(amount_dec * 100)
    client, key_id = get_razorpay_client()
    if not client:
        return {
            'success': False,
            'error': 'Razorpay Test/Live API credentials (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET) are not configured in .env.',
        }

    try:
        order_data = {
            'amount': amount_paise,
            'currency': getattr(settings, 'RAZORPAY_CURRENCY', 'INR'),
            'receipt': str(receipt_id)[:40],
            'payment_capture': 1,
            'notes': notes or {'app': 'FoodieHub Taste of Madurai'},
        }
        order = client.order.create(data=order_data)
        return {
            'success': True,
            'order_id': order['id'],
            'amount': float(amount_dec),
            'amount_paise': order.get('amount', amount_paise),
            'currency': order.get('currency', 'INR'),
            'key_id': key_id,
            'is_live': True,
        }
    except Exception as exc:
        logger.warning("Razorpay order creation failed for receipt=%s: %s", receipt_id, exc)
        return {
            'success': False,
            'error': 'Unable to initialize Razorpay payment gateway. Please verify your Razorpay Test API keys and try again.',
        }


def verify_razorpay_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
    """
    Verifies Razorpay payment signature using the official Razorpay Python SDK utility
    against the server-side razorpay_order_id stored in SQLite.
    """
    client, _ = get_razorpay_client()
    if not client or not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return False

    try:
        client.utility.verify_payment_signature({
            'razorpay_order_id': str(razorpay_order_id).strip(),
            'razorpay_payment_id': str(razorpay_payment_id).strip(),
            'razorpay_signature': str(razorpay_signature).strip(),
        })
        return True
    except Exception as exc:
        logger.warning("Razorpay SDK signature verification failed: %s", exc)
        return False


def fetch_razorpay_payment_details(razorpay_payment_id, expected_order_id=None, expected_amount_inr=None):
    """
    Fetches payment details directly from Razorpay's server-side API and validates
    captured/authorized status, order_id binding, and amount in paise.
    """
    client, _ = get_razorpay_client()
    if not client or not razorpay_payment_id:
        return {'verified': False, 'error': 'Razorpay client is not configured.'}

    try:
        rzp_payment = client.payment.fetch(str(razorpay_payment_id).strip())
    except Exception as exc:
        logger.warning("Razorpay server-side payment fetch failed for %s: %s", razorpay_payment_id, exc)
        return {'verified': False, 'error': 'Unable to verify payment status with Razorpay server.'}

    fetched_order_id = (rzp_payment.get('order_id') or '').strip()
    if expected_order_id and fetched_order_id != str(expected_order_id).strip():
        return {'verified': False, 'error': 'Razorpay order ID mismatch on gateway record.'}

    expected_paise = None
    if expected_amount_inr is not None:
        expected_paise = int(Decimal(str(expected_amount_inr)) * 100)
        if int(rzp_payment.get('amount') or 0) != expected_paise:
            return {'verified': False, 'error': 'Razorpay payment amount does not match order total.'}

    status = (rzp_payment.get('status') or '').lower()
    if status == 'authorized' and expected_paise is not None:
        try:
            captured_payment = client.payment.capture(str(razorpay_payment_id).strip(), expected_paise)
            status = (captured_payment.get('status') or status).lower()
            rzp_payment = captured_payment
        except Exception as exc:
            logger.warning("Razorpay payment capture failed for %s: %s", razorpay_payment_id, exc)
            return {'verified': False, 'error': 'Authorized payment could not be captured.'}

    if status != 'captured':
        return {
            'verified': False,
            'status': status,
            'error': f"Payment status on Razorpay is '{status or 'unknown'}', not captured.",
        }

    return {
        'verified': True,
        'status': status,
        'method': rzp_payment.get('method', ''),
        'amount': rzp_payment.get('amount'),
        'order_id': fetched_order_id,
    }


def credit_customer_wallet(user, amount, category='topup', description='Wallet Top-up', reference=''):
    """
    Atomically credits funds to the customer's wallet balance
    and generates an immutable CreditTransaction passbook record.
    """
    amount = Decimal(str(amount))
    if amount <= 0:
        raise ValueError("Credit amount must be greater than zero.")

    with transaction.atomic():
        profile, _ = CustomerProfile.objects.select_for_update().get_or_create(
            user=user,
            defaults={'phone_number': f"User{user.id}", 'address': 'Madurai', 'city': 'Madurai'}
        )
        profile.credit_balance += amount
        profile.save()

        txn_id = f"TXN-{random.randint(100000, 999999)}"
        txn = CreditTransaction.objects.create(
            transaction_id=txn_id,
            user=user,
            transaction_type='credit',
            category=category,
            amount=amount,
            balance_after=profile.credit_balance,
            description=description,
            reference=reference or txn_id
        )

        return profile.credit_balance, txn


def debit_customer_wallet(user, amount, category='daily_order', description='Order Payment', reference=''):
    """
    Atomically checks balance and debits customer's wallet.
    Returns (success: bool, balance_or_error_message, transaction_obj)
    """
    amount = Decimal(str(amount))
    if amount <= 0:
        return False, "Debit amount must be greater than zero.", None

    with transaction.atomic():
        profile, _ = CustomerProfile.objects.select_for_update().get_or_create(
            user=user,
            defaults={'phone_number': f"User{user.id}", 'address': 'Madurai', 'city': 'Madurai'}
        )

        if profile.credit_balance < amount:
            return False, f"Insufficient wallet balance. Available: ₹{profile.credit_balance:.2f}, Required: ₹{amount:.2f}", None

        profile.credit_balance -= amount
        profile.save()

        txn_id = f"TXN-{random.randint(100000, 999999)}"
        txn = CreditTransaction.objects.create(
            transaction_id=txn_id,
            user=user,
            transaction_type='debit',
            category=category,
            amount=amount,
            balance_after=profile.credit_balance,
            description=description,
            reference=reference or txn_id
        )

        return True, profile.credit_balance, txn


def get_customer_payment_summary(user):
    """
    Calculates comprehensive financial summary metrics for customer payment dashboard.
    """
    profile, _ = CustomerProfile.objects.get_or_create(
        user=user,
        defaults={'phone_number': f"User{user.id}", 'address': 'Madurai', 'city': 'Madurai'}
    )

    completed_payments = Payment.objects.filter(user=user, status='completed')
    total_paid = sum((p.amount for p in completed_payments), Decimal('0.00'))

    pending_orders = Order.objects.filter(
        user=user
    ).exclude(status__in=['Delivered', 'Cancelled'])

    pending_order_amount = sum((o.total_amount for o in pending_orders if o.payment_method in ('cash', 'online', 'razorpay')), Decimal('0.00'))

    credit_txns = CreditTransaction.objects.filter(user=user, transaction_type='credit')
    debit_txns = CreditTransaction.objects.filter(user=user, transaction_type='debit')

    total_credited = sum((t.amount for t in credit_txns), Decimal('0.00'))
    total_debited = sum((t.amount for t in debit_txns), Decimal('0.00'))

    return {
        'wallet_balance': profile.credit_balance,
        'total_paid': total_paid,
        'pending_amount': pending_order_amount,
        'total_credited': total_credited,
        'total_debited': total_debited,
        'pending_orders_count': pending_orders.count(),
    }
