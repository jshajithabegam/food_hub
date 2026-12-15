import os
import re
import logging
from django.conf import settings

logger = logging.getLogger(__name__)


def normalize_phone_number(raw_phone, default_country_code='+91'):
    """
    Normalizes Indian mobile numbers into standard 10-digit national format (e.g. '9876543210')
    and E.164 international format (e.g. '+919876543210').
    Validates that Indian numbers have exactly 10 digits starting with 6, 7, 8, or 9.
    """
    cleaned = re.sub(r'[\s\-\(\)\.]', '', str(raw_phone or '').strip())
    if cleaned.startswith('+91'):
        digits = cleaned[3:]
    elif cleaned.startswith('91') and len(cleaned) == 12:
        digits = cleaned[2:]
    elif cleaned.startswith('0') and len(cleaned) == 11:
        digits = cleaned[1:]
    elif cleaned.startswith('+'):
        digits = cleaned[1:]
    else:
        digits = cleaned

    is_valid = bool(re.match(r'^[6-9]\d{9}$', digits))
    country_prefix = (getattr(settings, 'SMS_DEFAULT_COUNTRY_CODE', default_country_code) or '+91').strip()
    if not country_prefix.startswith('+'):
        country_prefix = f"+{country_prefix}"

    return {
        'is_valid': is_valid,
        'national': digits,
        'e164': f"{country_prefix}{digits}" if is_valid else f"+{digits}",
        'masked': f"{country_prefix} {digits[:5]} ****{digits[-2:]}" if len(digits) == 10 else cleaned,
    }


def _load_twilio_config():
    """
    Reads Twilio Verify configuration securely from environment variables / Django settings.
    Never logs or returns secret values.
    """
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

    account_sid = (
        getattr(settings, 'TWILIO_ACCOUNT_SID', '')
        or os.environ.get('TWILIO_ACCOUNT_SID', '')
        or env_vars.get('TWILIO_ACCOUNT_SID', '')
    ).strip()
    api_key = (
        getattr(settings, 'TWILIO_API_KEY', '')
        or os.environ.get('TWILIO_API_KEY', '')
        or env_vars.get('TWILIO_API_KEY', '')
    ).strip()
    api_secret = (
        getattr(settings, 'TWILIO_API_SECRET', '')
        or os.environ.get('TWILIO_API_SECRET', '')
        or env_vars.get('TWILIO_API_SECRET', '')
    ).strip()
    verify_service_sid = (
        getattr(settings, 'TWILIO_VERIFY_SERVICE_SID', '')
        or os.environ.get('TWILIO_VERIFY_SERVICE_SID', '')
        or env_vars.get('TWILIO_VERIFY_SERVICE_SID', '')
    ).strip()

    return {
        'account_sid': account_sid,
        'api_key': api_key,
        'api_secret': api_secret,
        'verify_service_sid': verify_service_sid,
    }


def _get_twilio_verify_client():
    """
    Instantiates Twilio REST client using API Key SID, API Key Secret, and Account SID.
    Returns (client, verify_service_sid, error_message).
    """
    cfg = _load_twilio_config()
    missing = []
    if not cfg['account_sid']:
        missing.append('TWILIO_ACCOUNT_SID')
    if not cfg['api_key']:
        missing.append('TWILIO_API_KEY')
    if not cfg['api_secret']:
        missing.append('TWILIO_API_SECRET')
    if not cfg['verify_service_sid']:
        missing.append('TWILIO_VERIFY_SERVICE_SID')

    if missing:
        return None, None, (
            f"Twilio Verify API is not fully configured. Missing environment variable(s): {', '.join(missing)}."
        )

    try:
        from twilio.rest import Client
        client = Client(cfg['api_key'], cfg['api_secret'], cfg['account_sid'])
        return client, cfg['verify_service_sid'], None
    except Exception:
        logger.exception("Failed to initialize Twilio Verify client.")
        return None, None, "Unable to initialize Twilio Verify SMS service. Please check server configuration."


def _format_twilio_error(exc, action='send'):
    """Converts TwilioRestException into safe, clear, customer-friendly error messages without leaking credentials."""
    code = getattr(exc, 'code', None)
    status = getattr(exc, 'status', None)

    if status == 401 or code in (20003, 20005):
        return "Twilio authentication failed. Please check TWILIO_ACCOUNT_SID, TWILIO_API_KEY, and TWILIO_API_SECRET in .env."
    if status == 429 or code in (60203, 20429):
        return "Too many OTP attempts. Please wait a few minutes before requesting another code."
    if code == 60202:
        return "Maximum verification check attempts reached. Please request a new OTP."
    if status == 404 or code == 20404:
        return "OTP has expired or was not found. Please click Resend OTP to receive a fresh code."
    if code in (60200, 21211, 21614):
        return "Invalid mobile number format for SMS delivery. Please enter a valid 10-digit Indian mobile number."
    if code == 21608:
        return "Twilio trial account restriction: this recipient mobile number must be verified in Twilio Console."

    if action == 'verify':
        return "Unable to verify OTP with Twilio Verify right now. Please try again."
    return "Unable to send SMS OTP via Twilio Verify right now. Please verify your Twilio configuration and try again."


def send_twilio_verify_otp(phone_number):
    """
    Sends a real SMS OTP via Twilio Verify v2 API.
    Never generates dummy or local OTPs.
    """
    norm = normalize_phone_number(phone_number)
    if not norm['is_valid']:
        return {
            'success': False,
            'phone_e164': norm['e164'],
            'phone_national': norm['national'],
            'masked': norm['masked'],
            'verify_sid': None,
            'error': 'Please enter a valid 10-digit Indian mobile number (starting with 6, 7, 8, or 9).',
        }

    client, service_sid, cfg_err = _get_twilio_verify_client()
    if cfg_err:
        return {
            'success': False,
            'phone_e164': norm['e164'],
            'phone_national': norm['national'],
            'masked': norm['masked'],
            'verify_sid': None,
            'error': cfg_err,
        }

    try:
        verification = client.verify.v2.services(service_sid).verifications.create(
            to=norm['e164'],
            channel='sms',
        )
        logger.info("Twilio Verify SMS initiated for %s (status=%s)", norm['masked'], verification.status)
        return {
            'success': True,
            'phone_e164': norm['e164'],
            'phone_national': norm['national'],
            'masked': norm['masked'],
            'verify_sid': verification.sid,
            'status': verification.status,
            'error': None,
        }
    except Exception as exc:
        err_msg = _format_twilio_error(exc, action='send')
        logger.warning("Twilio Verify send failed for %s (code=%s, status=%s)", norm['masked'], getattr(exc, 'code', None), getattr(exc, 'status', None))
        return {
            'success': False,
            'phone_e164': norm['e164'],
            'phone_national': norm['national'],
            'masked': norm['masked'],
            'verify_sid': None,
            'error': err_msg,
        }


def check_twilio_verify_otp(phone_number, otp_code):
    """
    Verifies a 6-digit OTP code strictly using Twilio Verify v2 API verification_checks.
    Never trusts frontend flags or local codes.
    """
    norm = normalize_phone_number(phone_number)
    clean_code = re.sub(r'[\s\-]', '', str(otp_code or '').strip())

    if not norm['is_valid']:
        return {'verified': False, 'error': 'Invalid mobile number format.'}

    if not re.match(r'^\d{4,10}$', clean_code):
        return {'verified': False, 'error': 'Please enter the 6-digit numeric OTP sent to your mobile.'}

    client, service_sid, cfg_err = _get_twilio_verify_client()
    if cfg_err:
        return {'verified': False, 'error': cfg_err}

    try:
        check = client.verify.v2.services(service_sid).verification_checks.create(
            to=norm['e164'],
            code=clean_code,
        )
        if getattr(check, 'status', None) == 'approved':
            logger.info("Twilio Verify OTP approved for %s", norm['masked'])
            return {
                'verified': True,
                'status': check.status,
                'phone_e164': norm['e164'],
                'phone_national': norm['national'],
                'error': None,
            }
        return {
            'verified': False,
            'status': getattr(check, 'status', 'pending'),
            'error': 'Incorrect OTP code. Please check your SMS and try again.',
        }
    except Exception as exc:
        err_msg = _format_twilio_error(exc, action='verify')
        logger.warning("Twilio Verify check failed for %s (code=%s, status=%s)", norm['masked'], getattr(exc, 'code', None), getattr(exc, 'status', None))
        return {
            'verified': False,
            'error': err_msg,
        }
