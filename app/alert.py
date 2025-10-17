import hmac, hashlib, json, asyncio, httpx
from loguru import logger


def _hmac_signature(secret: str, body: dict) -> str:
    msg = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


async def send_webhook(url: str, payload: dict, secret: str = "", max_retries: int = 3):
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-Signature"] = _hmac_signature(secret, payload)
    backoff = 1.0
    async with httpx.AsyncClient(timeout=10.0) as client:
        for attempt in range(1, max_retries + 1):
            try:
                r = await client.post(url, json=payload, headers=headers)
                r.raise_for_status()
                logger.info(
                    "Webhook sent: {} {}",
                    payload.get("camera_id"),
                    payload.get("label"),
                )
                return
            except Exception as e:
                logger.warning("Webhook attempt {} failed: {}", attempt, e)
                await asyncio.sleep(backoff)
                backoff *= 2
    logger.error("Webhook failed after retries.")


async def send_op500_trigger(base_url: str, port: int, event_type: str):
    """Send OP500 trigger using required URL shape.

    POST {base_url}/trigger/port/{port}?type={event_type}
    Body can be empty JSON ({}). Success is HTTP 200.
    """
    url = f"{base_url.rstrip('/')}/trigger/{port}?type={event_type}"

    logger.error(url)
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            r = await client.post(url, json={})
            logger.error(r)
            if r.status_code == 200:
                logger.info("Trigger sent to OP500 on port {} type={}", port, event_type)
            else:
                logger.warning("Trigger failed ({}): {}", r.status_code, r.text)
        except Exception as e:
            logger.error("Trigger send error: {}", e)

