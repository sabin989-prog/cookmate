import base64
import json
from decimal import Decimal
from unittest import mock
from urllib.error import URLError

from django.test import SimpleTestCase, override_settings

from payments import esewa
from payments.models import Payment

SANDBOX = {
    "ESEWA_PRODUCT_CODE": "EPAYTEST",
    "ESEWA_SECRET_KEY": "8gBm/:&EnhH.1/q",  # eSewa's public test (UAT) key, from their developer docs
    "ESEWA_PAYMENT_URL": "https://rc-epay.esewa.com.np/api/epay/main/v2/form",
    "ESEWA_STATUS_URL": "https://rc.esewa.com.np/api/epay/transaction/status/",
}
RESPONSE_FIELDS = "transaction_code,status,total_amount,transaction_uuid,product_code,signed_field_names"


def signed_response(**changes):
    """A response shaped like eSewa's, correctly signed with the test key."""
    payload = {
        "transaction_code": "0LD5CEH",
        "status": "COMPLETE",
        "total_amount": "100.0",
        "transaction_uuid": "240613-134231",
        "product_code": "EPAYTEST",
        "signed_field_names": RESPONSE_FIELDS,
    }
    payload.update(changes)
    payload["signature"] = esewa.sign(payload, payload["signed_field_names"], secret=SANDBOX["ESEWA_SECRET_KEY"])
    return payload


def encode(payload):
    return base64.b64encode(json.dumps(payload).encode()).decode()


@override_settings(**SANDBOX)
class AmountTests(SimpleTestCase):
    def test_format_amount(self):
        cases = {"100": "100", "100.00": "100", "99.50": "99.5", "1000": "1000", "0.5": "0.5", "1E+3": "1000"}
        for given, expected in cases.items():
            self.assertEqual(esewa.format_amount(Decimal(given)), expected, given)

    def test_parse_amount_understands_eSewas_comma(self):
        self.assertEqual(esewa.parse_amount("1,000.0"), Decimal("1000.0"))
        self.assertEqual(esewa.parse_amount("100"), Decimal("100"))
        self.assertEqual(esewa.parse_amount(" 99.5 "), Decimal("99.5"))

    def test_parse_amount_rejects_rubbish(self):
        for bad in ("abc", "", "1.2.3", "NaN-ish"):
            with self.assertRaises(esewa.EsewaResponseError, msg=bad):
                esewa.parse_amount(bad)


@override_settings(**SANDBOX)
class SigningTests(SimpleTestCase):
    def test_matches_the_example_in_eSewas_documentation(self):
        """eSewa's ePay page publishes this request and its signature. Our method must reproduce it exactly."""
        values = {"total_amount": "110", "transaction_uuid": "241028", "product_code": "EPAYTEST"}
        self.assertEqual(esewa.sign(values), "i94zsd3oXF6ZsSr/kGqT4sSzYQzjj1W/waxjWyRwaME=")

    def test_field_order_matters(self):
        values = {"total_amount": "110", "transaction_uuid": "241028", "product_code": "EPAYTEST"}
        swapped = esewa.sign(values, "transaction_uuid,total_amount,product_code")
        self.assertNotEqual(swapped, esewa.sign(values))

    def test_a_different_secret_gives_a_different_signature(self):
        values = {"total_amount": "110", "transaction_uuid": "241028", "product_code": "EPAYTEST"}
        self.assertNotEqual(esewa.sign(values, secret="another-key"), esewa.sign(values))

    def test_missing_field_is_an_error(self):
        with self.assertRaises(esewa.EsewaResponseError):
            esewa.sign({"total_amount": "110"})

    @override_settings(ESEWA_SECRET_KEY="")
    def test_missing_secret_is_a_clear_config_error(self):
        with self.assertRaises(esewa.EsewaConfigError):
            esewa.sign({"total_amount": "1", "transaction_uuid": "a", "product_code": "b"})


@override_settings(**SANDBOX)
class PaymentFormTests(SimpleTestCase):
    def build(self, amount="100.00"):
        payment = Payment(amount=Decimal(amount), transaction_uuid="abc-123")
        return esewa.build_payment_form(payment, "https://cookmate.test/ok/", "https://cookmate.test/no/")

    def test_has_every_field_eSewa_requires_and_none_is_empty(self):
        form = self.build()
        required = {
            "amount", "tax_amount", "product_service_charge", "product_delivery_charge", "total_amount",
            "transaction_uuid", "product_code", "success_url", "failure_url", "signed_field_names", "signature",
        }
        self.assertEqual(set(form["fields"]), required)
        self.assertTrue(all(value != "" for value in form["fields"].values()))

    def test_values(self):
        form = self.build("99.50")
        fields = form["fields"]
        self.assertEqual(form["action"], SANDBOX["ESEWA_PAYMENT_URL"])
        self.assertEqual((fields["amount"], fields["total_amount"]), ("99.5", "99.5"))
        self.assertEqual((fields["tax_amount"], fields["product_service_charge"], fields["product_delivery_charge"]), ("0", "0", "0"))
        self.assertEqual(fields["transaction_uuid"], "abc-123")
        self.assertEqual(fields["product_code"], "EPAYTEST")
        self.assertEqual(fields["signed_field_names"], "total_amount,transaction_uuid,product_code")

    def test_signature_covers_the_amount_and_uuid_that_are_sent(self):
        fields = self.build("150")["fields"]
        again = esewa.sign({"total_amount": "150", "transaction_uuid": "abc-123", "product_code": "EPAYTEST"})
        self.assertEqual(fields["signature"], again)

    def test_total_equals_amount_plus_charges(self):
        fields = self.build("250")["fields"]
        parts = sum(Decimal(fields[k]) for k in ("amount", "tax_amount", "product_service_charge", "product_delivery_charge"))
        self.assertEqual(parts, Decimal(fields["total_amount"]))


@override_settings(**SANDBOX)
class CallbackTests(SimpleTestCase):
    def test_decode_round_trip(self):
        payload = signed_response()
        self.assertEqual(esewa.decode_callback(encode(payload)), payload)

    def test_decode_accepts_missing_padding(self):
        payload = signed_response()
        self.assertEqual(esewa.decode_callback(encode(payload).rstrip("=")), payload)

    def test_decode_rejects_unreadable_data(self):
        for bad in (None, "", "   ", "!!!not-base64!!!", base64.b64encode(b"not json").decode(),
                    base64.b64encode(b"[1, 2]").decode(), base64.b64encode(b"\xff\xfe").decode()):
            with self.assertRaises(esewa.EsewaResponseError, msg=repr(bad)):
                esewa.decode_callback(bad)

    def test_a_correctly_signed_response_verifies(self):
        self.assertTrue(esewa.verify_callback(signed_response()))

    def test_amount_with_a_comma_verifies_when_signed_as_sent(self):
        """eSewa writes '1,000.0'. The signature covers the text exactly as sent."""
        self.assertTrue(esewa.verify_callback(signed_response(total_amount="1,000.0")))

    def test_changing_any_signed_value_breaks_the_signature(self):
        for field, value in (("total_amount", "1.0"), ("status", "COMPLETE "), ("transaction_uuid", "other"),
                             ("product_code", "OTHER"), ("transaction_code", "XXXX")):
            payload = signed_response()
            payload[field] = value
            self.assertFalse(esewa.verify_callback(payload), field)

    def test_signature_from_another_key_is_rejected(self):
        payload = signed_response()
        payload["signature"] = esewa.sign(payload, payload["signed_field_names"], secret="attacker-key")
        self.assertFalse(esewa.verify_callback(payload))

    def test_missing_or_empty_signature_is_rejected(self):
        for change in ({"signature": ""}, {"signature": None}, {"signature": 123}):
            payload = signed_response()
            payload.update(change)
            self.assertFalse(esewa.verify_callback(payload), change)
        payload = signed_response()
        del payload["signature"]
        self.assertFalse(esewa.verify_callback(payload))

    def test_a_signature_that_skips_the_important_fields_is_rejected(self):
        """An attacker cannot choose to sign only harmless fields."""
        names = "transaction_code,signed_field_names"
        payload = {"transaction_code": "0LD5CEH", "status": "COMPLETE", "total_amount": "1", "transaction_uuid": "x",
                   "product_code": "EPAYTEST", "signed_field_names": names}
        payload["signature"] = esewa.sign(payload, names)
        self.assertFalse(esewa.verify_callback(payload))

    def test_naming_a_field_that_is_not_there_is_rejected(self):
        payload = signed_response()
        payload["signed_field_names"] += ",not_present"
        self.assertFalse(esewa.verify_callback(payload))


@override_settings(**SANDBOX)
class StatusCheckTests(SimpleTestCase):
    def check(self, response, uuid="abc-123", amount="100"):
        with mock.patch("payments.esewa._http_get_json", return_value=response) as fake:
            result = esewa.check_status(uuid, Decimal(amount))
        return result, fake

    def test_asks_the_right_url(self):
        result, fake = self.check({"status": "COMPLETE", "ref_id": "0007G36"}, amount="100.00")
        called = fake.call_args.args[0]
        self.assertTrue(called.startswith("https://rc.esewa.com.np/api/epay/transaction/status/?"))
        for part in ("product_code=EPAYTEST", "total_amount=100", "transaction_uuid=abc-123"):
            self.assertIn(part, called)
        self.assertEqual(result["status"], "COMPLETE")

    def test_every_documented_status_is_passed_through(self):
        for status in ("COMPLETE", "PENDING", "FULL_REFUND", "PARTIAL_REFUND", "AMBIGUOUS", "NOT_FOUND", "CANCELED"):
            result, _ = self.check({"status": status, "ref_id": None})
            self.assertEqual(result["status"], status)

    def test_eSewa_saying_it_is_unavailable_is_reported_as_unavailable(self):
        with mock.patch("payments.esewa._http_get_json", return_value={"code": 0, "error_message": "Service is currently unavailable"}):
            with self.assertRaises(esewa.EsewaUnavailable):
                esewa.check_status("abc-123", Decimal("100"))

    def test_a_response_that_is_not_a_dict_is_an_error(self):
        with mock.patch("payments.esewa._http_get_json", return_value=["nope"]):
            with self.assertRaises(esewa.EsewaResponseError):
                esewa.check_status("abc-123", Decimal("100"))

    def test_network_failure_is_reported_as_unavailable(self):
        with mock.patch("payments.esewa.urlopen", side_effect=URLError("no internet")):
            with self.assertRaises(esewa.EsewaUnavailable):
                esewa.check_status("abc-123", Decimal("100"))

    def test_timeout_and_bad_json_are_reported_as_unavailable(self):
        with mock.patch("payments.esewa.urlopen", side_effect=TimeoutError()):
            with self.assertRaises(esewa.EsewaUnavailable):
                esewa.check_status("abc-123", Decimal("100"))
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = b"<html>gateway error</html>"
        with mock.patch("payments.esewa.urlopen", return_value=fake):
            with self.assertRaises(esewa.EsewaUnavailable):
                esewa.check_status("abc-123", Decimal("100"))

    def test_reads_json_from_a_successful_response(self):
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = b'{"status": "COMPLETE", "ref_id": "0001TS9"}'
        with mock.patch("payments.esewa.urlopen", return_value=fake) as opened:
            result = esewa.check_status("abc-123", Decimal("100"))
        self.assertEqual(result["ref_id"], "0001TS9")
        self.assertEqual(opened.call_args.kwargs["timeout"], esewa.STATUS_TIMEOUT_SECONDS)
