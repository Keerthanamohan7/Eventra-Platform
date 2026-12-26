import hashlib
import hmac
import secrets
from flask import current_app
import razorpay


def razorpay_configured():
    kid = current_app.config.get("RAZORPAY_KEY_ID", "")
    ksec = current_app.config.get("RAZORPAY_KEY_SECRET", "")
    return bool(kid and ksec)


def _client():
    return razorpay.Client(
        auth=(current_app.config["RAZORPAY_KEY_ID"], current_app.config["RAZORPAY_KEY_SECRET"])
    )


def _sandbox_secret():
    return current_app.config["TEST_SIM_SECRET"]


def create_gateway_order(amount_inr: float, receipt: str, notes: dict | None = None):
    """Create a Razorpay order (live/test keys) or dev/test sandbox order when keys are unset."""
    paise = max(100, int(round(float(amount_inr) * 100)))
    if razorpay_configured():
        order = _client().order.create({
            "amount": paise,
            "currency": "INR",
            "receipt": receipt[:40],
            "notes": notes or {},
            "payment_capture": 1,
        })
        return {
            "gateway": "razorpay",
            "order_id": order["id"],
            "amount": paise,
            "currency": order.get("currency", "INR"),
            "key_id": current_app.config["RAZORPAY_KEY_ID"],
            "test_mode": current_app.config["RAZORPAY_KEY_ID"].startswith("rzp_test_"),
        }

    if current_app.config.get("APP_ENV") == "production" and not current_app.config.get("TESTING"):
        raise RuntimeError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be configured in production.")

    order_id = "order_sim_" + secrets.token_hex(8)
    return {
        "gateway": "razorpay_test_sim",
        "order_id": order_id,
        "amount": paise,
        "currency": "INR",
        "key_id": "",
        "test_mode": True,
    }


def compute_hmac_signature(order_id: str, payment_id: str, secret: str) -> str:
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def sign_test_sim_payment(order_id: str, payment_id: str) -> str:
    """Server-side HMAC test signer used only for razorpay_test_sim gateway mode."""
    return compute_hmac_signature(order_id, payment_id, _sandbox_secret())


def verify_gateway_signature(order_id: str, payment_id: str, signature: str, gateway: str = "razorpay") -> bool:
    if not order_id or not payment_id or not signature:
        return False
    if gateway == "razorpay" and razorpay_configured():
        expected = compute_hmac_signature(order_id, payment_id, current_app.config["RAZORPAY_KEY_SECRET"])
        return hmac.compare_digest(expected, signature)
    if gateway == "razorpay_test_sim" and (
        current_app.config.get("APP_ENV") != "production" or current_app.config.get("TESTING")
    ):
        expected = compute_hmac_signature(order_id, payment_id, _sandbox_secret())
        return hmac.compare_digest(expected, signature)
    return False


def refund_gateway_payment(payment_id: str, amount_inr: float, gateway: str = "razorpay"):
    paise = max(100, int(round(float(amount_inr) * 100)))
    if gateway == "razorpay" and razorpay_configured() and payment_id:
        res = _client().payment.refund(payment_id, {"amount": paise})
        return {"refund_id": res["id"], "status": res.get("status", "processed")}
    if gateway == "razorpay_test_sim" or not razorpay_configured():
        return {"refund_id": "rfnd_sim_" + secrets.token_hex(6), "status": "processed"}
    raise RuntimeError("Cannot process refund without configured payment gateway.")
