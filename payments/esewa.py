"""
eSewa ePay v2 helper. Owner: Member 1.

Based on eSewa's developer documentation (https://developer.esewa.com.np/pages/Epay):

1. We send the customer to eSewa with a signed form (signature = HMAC-SHA256, base64, over
   "total_amount=..,transaction_uuid=..,product_code=..", in that order).
2. eSewa sends the customer back to our success URL with ?data=<base64 JSON>.
3. We NEVER trust that redirect on its own. We verify its signature, and we ask eSewa directly
   (status check API) whether the payment is COMPLETE. The status check is the final word.

Nothing here touches the database, so it is easy to test.
"""
import base64
import binascii
import hashlib
import hmac
import json
from decimal import Decimal, InvalidOperation
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings

REQUEST_SIGNED_FIELDS = "total_amount,transaction_uuid,product_code"
# A response must sign at least these, or its signature proves nothing about this payment.
REQUIRED_RESPONSE_FIELDS = {"transaction_uuid", "total_amount", "status", "product_code"}
STATUS_TIMEOUT_SECONDS = 10

# Status values from the status check API.
COMPLETE = "COMPLETE"


class EsewaError(Exception):
    """Base class for everything that can go wrong talking to eSewa."""


class EsewaConfigError(EsewaError):
    """A setting such as ESEWA_SECRET_KEY is missing."""


class EsewaResponseError(EsewaError):
    """eSewa (or someone pretending to be) sent something we cannot read."""


class EsewaUnavailable(EsewaError):
    """eSewa could not be reached or did not answer properly. The payment may still be fine: try again later."""


def _setting(name):
    value = getattr(settings, name, "")
    if not value:
        raise EsewaConfigError(f"{name} is not set. See .env.example.")
    return value


# --- amounts ------------------------------------------------------------------------------------

def format_amount(amount):
    """Decimal -> the text we send and sign: Decimal('100.00') -> '100', Decimal('99.50') -> '99.5'."""
    return format(Decimal(amount).normalize(), "f")


def parse_amount(text):
    """eSewa writes big amounts with a comma ('1,000.0'). '1,000.0' -> Decimal('1000.0')."""
    try:
        return Decimal(str(text).replace(",", "").strip())
    except InvalidOperation as error:
        raise EsewaResponseError(f"Not an amount: {text!r}") from error


# --- signing ------------------------------------------------------------------------------------

def sign(values, field_names=REQUEST_SIGNED_FIELDS, secret=None):
    """HMAC-SHA256 (base64) over 'name=value' for each name in `field_names`, in that order."""
    secret = secret or _setting("ESEWA_SECRET_KEY")
    try:
        message = ",".join(f"{name}={values[name]}" for name in (n.strip() for n in field_names.split(",")))
    except KeyError as error:
        raise EsewaResponseError(f"Missing field {error} for the signature") from error
    digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def build_payment_form(payment, success_url, failure_url):
    """
    Everything the browser needs to start a payment: {"action": <eSewa URL>, "fields": {name: value}}.
    Every field is required by eSewa and none may be empty, so unused charges are "0".
    """
    total = format_amount(payment.amount)
    fields = {
        "amount": total,
        "tax_amount": "0",
        "product_service_charge": "0",
        "product_delivery_charge": "0",
        "total_amount": total,
        "transaction_uuid": payment.transaction_uuid,
        "product_code": _setting("ESEWA_PRODUCT_CODE"),
        "success_url": success_url,
        "failure_url": failure_url,
        "signed_field_names": REQUEST_SIGNED_FIELDS,
    }
    fields["signature"] = sign(fields, REQUEST_SIGNED_FIELDS)
    return {"action": _setting("ESEWA_PAYMENT_URL"), "fields": fields}


# --- the customer coming back --------------------------------------------------------------------

def decode_callback(data):
    """The ?data=... value from the success URL (base64 JSON) -> dict. Raises EsewaResponseError if unreadable."""
    if not data:
        raise EsewaResponseError("No data in the response")
    try:
        text = str(data).strip()
        raw = base64.b64decode(text + "=" * (-len(text) % 4), validate=False)
        payload = json.loads(raw.decode("utf-8"))
    except (binascii.Error, ValueError) as error:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        raise EsewaResponseError("The response could not be read") from error
    if not isinstance(payload, dict):
        raise EsewaResponseError("The response is not what we expect")
    return payload


def verify_callback(payload):
    """
    True only if the response carries a valid signature over the fields it names, and those fields
    include the ones that identify this payment. Compares in constant time.
    """
    signature = payload.get("signature")
    field_names = payload.get("signed_field_names")
    if not signature or not field_names or not isinstance(signature, str) or not isinstance(field_names, str):
        return False
    names = {name.strip() for name in field_names.split(",")}
    if not REQUIRED_RESPONSE_FIELDS <= names:
        return False
    try:
        expected = sign(payload, field_names)
    except EsewaResponseError:
        return False
    return hmac.compare_digest(expected, signature)


# --- asking eSewa directly --------------------------------------------------------------------------

def _http_get_json(url):
    """GET a URL and parse the JSON. A separate function so tests can replace it."""
    try:
        with urlopen(url, timeout=STATUS_TIMEOUT_SECONDS) as response:  # noqa: S310 (URL comes from our settings)
            return json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError, OSError) as error:
        raise EsewaUnavailable("Could not reach eSewa to check the payment") from error


def check_status(transaction_uuid, total_amount):
    """
    Ask eSewa for the real state of a payment. Returns the JSON as a dict with at least "status"
    (COMPLETE, PENDING, FULL_REFUND, PARTIAL_REFUND, AMBIGUOUS, NOT_FOUND or CANCELED) and "ref_id".
    """
    query = urlencode(
        {
            "product_code": _setting("ESEWA_PRODUCT_CODE"),
            "total_amount": format_amount(total_amount),
            "transaction_uuid": transaction_uuid,
        }
    )
    data = _http_get_json(f"{_setting('ESEWA_STATUS_URL')}?{query}")
    if not isinstance(data, dict):
        raise EsewaResponseError("The status response is not what we expect")
    if "status" not in data:
        # eSewa answers {"code": 0, "error_message": "Service is currently unavailable"} when it is down.
        raise EsewaUnavailable(str(data.get("error_message", "eSewa gave no status")))
    return data
