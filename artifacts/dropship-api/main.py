import os
import re
import json
import hmac
import hashlib
import math
import secrets
import httpx
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Query, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from database import get_connection, init_db, seed_data
from bs4 import BeautifulSoup

app = FastAPI(title="Dropship Manager API", root_path="/api")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()
    seed_data()


# ── Pydantic models ──────────────────────────────────────────────────────────

class CreateProductInput(BaseModel):
    name: str
    sku: str
    description: Optional[str] = None
    cost_price: float
    sell_price: float
    stock_quantity: int = 0
    status: Optional[str] = "active"
    supplier_id: Optional[int] = None
    supplier_url: Optional[str] = None


class CreateSupplierInput(BaseModel):
    name: str
    website: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    country: Optional[str] = None
    notes: Optional[str] = None


class CreateOrderItemInput(BaseModel):
    product_id: int
    quantity: int
    unit_price: float


class CreateOrderInput(BaseModel):
    customer_name: str
    customer_email: Optional[str] = None
    customer_address: Optional[str] = None
    notes: Optional[str] = None
    items: List[CreateOrderItemInput]


class UpdateOrderInput(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    customer_address: Optional[str] = None


class FulfillOrderInput(BaseModel):
    tracking_number: str
    tracking_company: Optional[str] = None
    notify_customer: Optional[bool] = True


class ShopifySettingsInput(BaseModel):
    store_url: str
    access_token: str
    webhook_secret: Optional[str] = None


# ── Helpers ──────────────────────────────────────────────────────────────────

def row_to_dict(row):
    if row is None:
        return None
    d = dict(row)
    for k, v in d.items():
        if isinstance(v, datetime):
            d[k] = v.isoformat()
    return d


def generate_order_number(conn) -> str:
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as cnt FROM orders")
    count = cur.fetchone()["cnt"]
    cur.close()
    return f"ORD-{(count + 1):04d}"


def detect_supplier_platform(url: str) -> str:
    if not url:
        return "other"
    url_lower = url.lower()
    if "aliexpress.com" in url_lower:
        return "aliexpress"
    if "amazon.com" in url_lower or "amazon.co" in url_lower:
        return "amazon"
    return "other"


# ── Health ───────────────────────────────────────────────────────────────────

@app.get("/healthz")
def health_check():
    return {"status": "ok"}


# ── Product URL Prefill ───────────────────────────────────────────────────────

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def _extract_price(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    match = re.search(r"[\d,]+\.?\d*", text.replace(",", ""))
    if match:
        try:
            return float(match.group().replace(",", ""))
        except ValueError:
            return None
    return None


def _auto_sku(name: str) -> str:
    parts = [w[:3].upper() for w in name.split() if w.isalpha()][:3]
    return "-".join(parts) + f"-{abs(hash(name)) % 9000 + 1000}" if parts else "PRD-" + str(abs(hash(name)) % 9000 + 1000)


@app.get("/products/prefill")
async def prefill_product_from_url(url: str = Query(..., description="Supplier product URL")):
    try:
        async with httpx.AsyncClient(headers=BROWSER_HEADERS, follow_redirects=True, timeout=15) as client:
            resp = await client.get(url)
            html = resp.text
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not fetch URL: {e}")

    soup = BeautifulSoup(html, "lxml")

    name = None
    description = None
    price = None

    # 1. Try JSON-LD structured data (most reliable)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                data = data[0]
            if data.get("@type") in ("Product", "ItemPage"):
                name = name or data.get("name")
                description = description or data.get("description")
                offers = data.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0]
                price = price or _extract_price(str(offers.get("price", "")))
        except Exception:
            pass

    # 2. Open Graph meta tags
    def og(prop):
        tag = soup.find("meta", property=f"og:{prop}") or soup.find("meta", attrs={"name": f"og:{prop}"})
        return tag["content"].strip() if tag and tag.get("content") else None

    name = name or og("title")
    description = description or og("description")
    price = price or _extract_price(og("price:amount"))

    # 3. AliExpress: try to find data embedded in window.runParams script
    if not name or not price:
        for script in soup.find_all("script"):
            text = script.string or ""
            if "runParams" in text and "subject" in text:
                m = re.search(r'"subject"\s*:\s*"([^"]{10,})"', text)
                if m and not name:
                    name = m.group(1).encode().decode("unicode_escape") if "\\u" in m.group(1) else m.group(1)
                m2 = re.search(r'"minActivityAmount"\s*:\s*"?([\d.]+)"?', text) or \
                     re.search(r'"minAmount"\s*:\s*"?([\d.]+)"?', text) or \
                     re.search(r'"price"\s*:\s*"?([\d.]+)"?', text)
                if m2 and not price:
                    price = _extract_price(m2.group(1))
                break

    # 4. Amazon-specific fallbacks
    if not name:
        el = soup.find(id="productTitle") or soup.find("span", {"class": "product-title-word-break"})
        if el:
            name = el.get_text(strip=True)
    if not price:
        for sel in ["#priceblock_ourprice", "#priceblock_dealprice", ".a-price .a-offscreen"]:
            el = soup.select_one(sel)
            if el:
                price = _extract_price(el.get_text(strip=True))
                break

    # 5. Generic title fallback
    if not name:
        title_tag = soup.find("title")
        if title_tag:
            raw = title_tag.get_text(strip=True)
            name = re.split(r"\||-|–|—|,", raw)[0].strip()

    # 6. Meta description fallback
    if not description:
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc and meta_desc.get("content"):
            description = meta_desc["content"].strip()

    if not name:
        raise HTTPException(status_code=422, detail="Could not extract product details from this URL. Try a direct product page link.")

    # Clean up description length
    if description and len(description) > 600:
        description = description[:600].rsplit(" ", 1)[0] + "…"

    return {
        "name": name[:200] if name else "",
        "description": description or "",
        "cost_price": price or 0.0,
        "sell_price": round((price or 0.0) * 2.5, 2),
        "sku": _auto_sku(name or "product"),
        "supplier_url": url,
    }


# ── Products ─────────────────────────────────────────────────────────────────

@app.get("/products")
def list_products(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    supplier_id: Optional[int] = Query(None),
):
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT p.*, s.name as supplier_name
        FROM products p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE 1=1
    """
    params = []
    if search:
        query += " AND (p.name ILIKE %s OR p.sku ILIKE %s)"
        params += [f"%{search}%", f"%{search}%"]
    if status:
        query += " AND p.status = %s"
        params.append(status)
    if supplier_id:
        query += " AND p.supplier_id = %s"
        params.append(supplier_id)
    query += " ORDER BY p.created_at DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.post("/products", status_code=201)
def create_product(data: CreateProductInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO products (name, sku, description, cost_price, sell_price, stock_quantity, status, supplier_id, supplier_url)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *
    """, (data.name, data.sku, data.description, data.cost_price,
          data.sell_price, data.stock_quantity, data.status or "active",
          data.supplier_id, data.supplier_url))
    product = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return row_to_dict(product)


@app.get("/products/{product_id}")
def get_product(product_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.*, s.name as supplier_name
        FROM products p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE p.id = %s
    """, (product_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")
    return row_to_dict(row)


@app.put("/products/{product_id}")
def update_product(product_id: int, data: CreateProductInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE products SET
            name=%s, sku=%s, description=%s, cost_price=%s, sell_price=%s,
            stock_quantity=%s, status=%s, supplier_id=%s, supplier_url=%s, updated_at=NOW()
        WHERE id=%s RETURNING *
    """, (data.name, data.sku, data.description, data.cost_price,
          data.sell_price, data.stock_quantity, data.status or "active",
          data.supplier_id, data.supplier_url, product_id))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")
    return row_to_dict(row)


@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE id=%s RETURNING id", (product_id,))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")


# ── Suppliers ─────────────────────────────────────────────────────────────────

@app.get("/suppliers")
def list_suppliers():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.*, COUNT(p.id) as product_count
        FROM suppliers s
        LEFT JOIN products p ON p.supplier_id = s.id
        GROUP BY s.id
        ORDER BY s.created_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.post("/suppliers", status_code=201)
def create_supplier(data: CreateSupplierInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO suppliers (name, website, contact_email, contact_phone, country, notes)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING *
    """, (data.name, data.website, data.contact_email,
          data.contact_phone, data.country, data.notes))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return row_to_dict(row)


@app.get("/suppliers/{supplier_id}")
def get_supplier(supplier_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.*, COUNT(p.id) as product_count
        FROM suppliers s
        LEFT JOIN products p ON p.supplier_id = s.id
        WHERE s.id = %s
        GROUP BY s.id
    """, (supplier_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return row_to_dict(row)


@app.put("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, data: CreateSupplierInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE suppliers SET
            name=%s, website=%s, contact_email=%s, contact_phone=%s,
            country=%s, notes=%s, updated_at=NOW()
        WHERE id=%s RETURNING *
    """, (data.name, data.website, data.contact_email,
          data.contact_phone, data.country, data.notes, supplier_id))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return row_to_dict(row)


@app.delete("/suppliers/{supplier_id}", status_code=204)
def delete_supplier(supplier_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM suppliers WHERE id=%s RETURNING id", (supplier_id,))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Supplier not found")


# ── Orders ────────────────────────────────────────────────────────────────────

def fetch_order_with_items(conn, order_id: int):
    cur = conn.cursor()
    cur.execute("SELECT * FROM orders WHERE id=%s", (order_id,))
    order = cur.fetchone()
    if not order:
        cur.close()
        return None
    order = row_to_dict(order)
    cur.execute("""
        SELECT oi.*, p.name as product_name, p.supplier_url
        FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id = %s
    """, (order_id,))
    items = [row_to_dict(r) for r in cur.fetchall()]
    order["items"] = items
    cur.close()
    return order


@app.get("/orders")
def list_orders(
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    fulfillment_status: Optional[str] = Query(None),
):
    conn = get_connection()
    cur = conn.cursor()
    query = "SELECT * FROM orders WHERE 1=1"
    params = []
    if status:
        query += " AND status = %s"
        params.append(status)
    if fulfillment_status:
        query += " AND fulfillment_status = %s"
        params.append(fulfillment_status)
    if search:
        query += " AND (customer_name ILIKE %s OR order_number ILIKE %s OR customer_email ILIKE %s)"
        params += [f"%{search}%", f"%{search}%", f"%{search}%"]
    query += " ORDER BY created_at DESC"
    cur.execute(query, params)
    orders = [row_to_dict(r) for r in cur.fetchall()]
    order_ids = [o["id"] for o in orders]
    if order_ids:
        cur.execute("""
            SELECT oi.*, p.name as product_name, p.supplier_url
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = ANY(%s)
        """, (order_ids,))
        items_by_order = {}
        for item in cur.fetchall():
            item = row_to_dict(item)
            items_by_order.setdefault(item["order_id"], []).append(item)
        for order in orders:
            order["items"] = items_by_order.get(order["id"], [])
    else:
        for order in orders:
            order["items"] = []
    cur.close()
    conn.close()
    return orders


@app.post("/orders", status_code=201)
def create_order(data: CreateOrderInput):
    conn = get_connection()
    order_number = generate_order_number(conn)
    total_amount = sum(i.quantity * i.unit_price for i in data.items)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (order_number, customer_name, customer_email, customer_address, notes, total_amount)
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
    """, (order_number, data.customer_name, data.customer_email,
          data.customer_address, data.notes, total_amount))
    order_id = cur.fetchone()["id"]
    for item in data.items:
        cur.execute("""
            INSERT INTO order_items (order_id, product_id, quantity, unit_price)
            VALUES (%s, %s, %s, %s)
        """, (order_id, item.product_id, item.quantity, item.unit_price))
    conn.commit()
    result = fetch_order_with_items(conn, order_id)
    cur.close()
    conn.close()
    return result


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    conn = get_connection()
    result = fetch_order_with_items(conn, order_id)
    conn.close()
    if not result:
        raise HTTPException(status_code=404, detail="Order not found")
    return result


@app.put("/orders/{order_id}")
def update_order(order_id: int, data: UpdateOrderInput):
    conn = get_connection()
    cur = conn.cursor()
    updates = []
    params = []
    if data.status is not None:
        updates.append("status=%s")
        params.append(data.status)
    if data.notes is not None:
        updates.append("notes=%s")
        params.append(data.notes)
    if data.customer_address is not None:
        updates.append("customer_address=%s")
        params.append(data.customer_address)
    if not updates:
        cur.close()
        result = fetch_order_with_items(conn, order_id)
        conn.close()
        if not result:
            raise HTTPException(status_code=404, detail="Order not found")
        return result
    updates.append("updated_at=NOW()")
    params.append(order_id)
    cur.execute(f"UPDATE orders SET {', '.join(updates)} WHERE id=%s RETURNING id", params)
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Order not found")
    result = fetch_order_with_items(conn, order_id)
    conn.close()
    return result


@app.delete("/orders/{order_id}", status_code=204)
def delete_order(order_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM orders WHERE id=%s RETURNING id", (order_id,))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")


@app.post("/orders/{order_id}/fulfill")
def fulfill_order(order_id: int, data: FulfillOrderInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE orders SET
            fulfillment_status='fulfilled',
            tracking_number=%s,
            tracking_company=%s,
            status='shipped',
            fulfilled_at=NOW(),
            updated_at=NOW()
        WHERE id=%s RETURNING *
    """, (data.tracking_number, data.tracking_company, order_id))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Order not found")

    # Attempt Shopify fulfillment if connected and order has a Shopify ID
    order_data = row_to_dict(row)
    shopify_order_id = order_data.get("shopify_order_id")
    if shopify_order_id and data.tracking_number:
        try:
            settings = _get_shopify_settings(conn)
            if settings:
                _push_shopify_fulfillment(
                    settings["store_url"],
                    settings["access_token"],
                    shopify_order_id,
                    data.tracking_number,
                    data.tracking_company or "",
                    data.notify_customer,
                )
        except Exception:
            pass

    result = fetch_order_with_items(conn, order_id)
    conn.close()
    return result


# ── Fulfillment Queue ─────────────────────────────────────────────────────────

@app.get("/fulfillment/queue")
def get_fulfillment_queue():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT o.*
        FROM orders o
        WHERE o.fulfillment_status = 'unfulfilled'
          AND o.status NOT IN ('cancelled')
        ORDER BY o.created_at ASC
    """)
    orders = [row_to_dict(r) for r in cur.fetchall()]
    order_ids = [o["id"] for o in orders]
    if order_ids:
        cur.execute("""
            SELECT oi.*, p.name as product_name, p.supplier_url, p.sku
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = ANY(%s)
        """, (order_ids,))
        items_by_order = {}
        for item in cur.fetchall():
            item = row_to_dict(item)
            items_by_order.setdefault(item["order_id"], []).append(item)
        for order in orders:
            order["items"] = items_by_order.get(order["id"], [])
    else:
        for order in orders:
            order["items"] = []
    cur.close()
    conn.close()
    return orders


@app.get("/fulfillment/stats")
def get_fulfillment_stats():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT fulfillment_status, COUNT(*) as count
        FROM orders
        WHERE status NOT IN ('cancelled')
        GROUP BY fulfillment_status
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    result = {"unfulfilled": 0, "fulfilled": 0}
    for r in rows:
        result[r["fulfillment_status"]] = r["count"]
    return result


# ── Shopify Integration ───────────────────────────────────────────────────────

# In-memory nonce store for OAuth CSRF protection
_oauth_states: set = set()

SHOPIFY_SCOPES = "read_orders,write_fulfillments,read_fulfillments,read_products"


def _shopify_app_host(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    dev = os.environ.get("REPLIT_DEV_DOMAIN", "")
    return dev if dev else "localhost"


@app.get("/shopify/oauth/start")
def shopify_oauth_start(shop: str = Query(...), request: Request = None):
    api_key = os.environ.get("SHOPIFY_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=500, detail="SHOPIFY_API_KEY is not configured. Set it in Secrets.")

    shop = shop.lower().strip().lstrip("https://").lstrip("http://").rstrip("/")
    if "." not in shop:
        shop = f"{shop}.myshopify.com"
    if not shop.endswith(".myshopify.com"):
        shop = f"{shop}.myshopify.com"

    state = secrets.token_urlsafe(24)
    _oauth_states.add(state)

    host = _shopify_app_host(request)
    redirect_uri = f"https://{host}/api/shopify/oauth/callback"

    oauth_url = (
        f"https://{shop}/admin/oauth/authorize"
        f"?client_id={api_key}"
        f"&scope={SHOPIFY_SCOPES}"
        f"&redirect_uri={redirect_uri}"
        f"&state={state}"
    )
    return RedirectResponse(url=oauth_url, status_code=302)


@app.get("/shopify/oauth/callback")
async def shopify_oauth_callback(
    request: Request,
    code: str = Query(...),
    shop: str = Query(...),
    state: str = Query(...),
    hmac_val: str = Query(None, alias="hmac"),
):
    api_key = os.environ.get("SHOPIFY_API_KEY", "")
    api_secret = os.environ.get("SHOPIFY_API_SECRET", "")
    if not api_key or not api_secret:
        raise HTTPException(status_code=500, detail="Shopify OAuth credentials not configured.")

    # Verify state
    if state not in _oauth_states:
        raise HTTPException(status_code=400, detail="Invalid OAuth state. Please try connecting again.")
    _oauth_states.discard(state)

    # Verify Shopify HMAC
    if hmac_val:
        params = {k: v for k, v in request.query_params.items() if k not in ("hmac", "signature")}
        msg = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        expected = hmac.new(api_secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, hmac_val):
            raise HTTPException(status_code=403, detail="HMAC verification failed.")

    # Exchange code for permanent access token
    async with httpx.AsyncClient(timeout=10) as client:
        token_resp = await client.post(
            f"https://{shop}/admin/oauth/access_token",
            json={"client_id": api_key, "client_secret": api_secret, "code": code},
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not obtain access token from Shopify.")
        token_data = token_resp.json()
        access_token = token_data.get("access_token")

    if not access_token:
        raise HTTPException(status_code=502, detail="Shopify did not return an access token.")

    # Save to DB
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM shopify_settings")
    cur.execute("""
        INSERT INTO shopify_settings (store_url, access_token)
        VALUES (%s, %s)
    """, (shop, access_token))
    conn.commit()
    cur.close()
    conn.close()

    # Auto-register webhook for orders/create
    host = _shopify_app_host(request)
    webhook_address = f"https://{host}/api/shopify/webhook"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            wh_resp = await client.post(
                f"https://{shop}/admin/api/2024-01/webhooks.json",
                headers={"X-Shopify-Access-Token": access_token, "Content-Type": "application/json"},
                json={"webhook": {"topic": "orders/create", "address": webhook_address, "format": "json"}},
            )
    except Exception:
        pass  # Webhook registration failure is non-fatal

    # Redirect back to the frontend
    return RedirectResponse(url="/integrations?connected=1", status_code=302)


def _get_shopify_settings(conn):
    cur = conn.cursor()
    cur.execute("SELECT * FROM shopify_settings ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    cur.close()
    return row_to_dict(row) if row else None


def _push_shopify_fulfillment(store_url: str, access_token: str, shopify_order_id: str,
                               tracking_number: str, tracking_company: str, notify: bool):
    url = f"https://{store_url}/admin/api/2024-01/orders/{shopify_order_id}/fulfillments.json"
    payload = {
        "fulfillment": {
            "tracking_number": tracking_number,
            "tracking_company": tracking_company,
            "notify_customer": notify,
        }
    }
    headers = {"X-Shopify-Access-Token": access_token, "Content-Type": "application/json"}
    resp = httpx.post(url, json=payload, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@app.get("/shopify/settings")
def get_shopify_settings():
    conn = get_connection()
    settings = _get_shopify_settings(conn)
    conn.close()
    if not settings:
        return {"connected": False}
    return {
        "connected": True,
        "store_url": settings["store_url"],
        "connected_at": settings["connected_at"],
    }


@app.post("/shopify/settings")
def save_shopify_settings(data: ShopifySettingsInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM shopify_settings")
    cur.execute("""
        INSERT INTO shopify_settings (store_url, access_token, webhook_secret)
        VALUES (%s, %s, %s) RETURNING *
    """, (data.store_url.replace("https://", "").replace("http://", "").strip("/"),
          data.access_token, data.webhook_secret))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return {"connected": True, "store_url": row["store_url"], "connected_at": row["connected_at"].isoformat()}


@app.delete("/shopify/settings", status_code=204)
def disconnect_shopify():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM shopify_settings")
    conn.commit()
    cur.close()
    conn.close()


@app.post("/shopify/webhook")
async def shopify_webhook(request: Request, x_shopify_hmac_sha256: Optional[str] = Header(None)):
    body = await request.body()

    # Verify HMAC signature if webhook secret is configured
    conn = get_connection()
    settings = _get_shopify_settings(conn)
    conn.close()

    if settings and settings.get("webhook_secret") and x_shopify_hmac_sha256:
        secret = settings["webhook_secret"].encode("utf-8")
        digest = hmac.new(secret, body, hashlib.sha256).digest()
        import base64
        computed = base64.b64encode(digest).decode()
        if not hmac.compare_digest(computed, x_shopify_hmac_sha256):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    import json
    try:
        payload = json.loads(body)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    shopify_order_id = str(payload.get("id", ""))
    customer = payload.get("customer", {}) or {}
    shipping = (payload.get("shipping_address") or {})
    billing = payload.get("billing_address") or {}
    address_parts = []
    addr = shipping or billing
    for field in ["address1", "address2", "city", "province", "zip", "country"]:
        val = addr.get(field)
        if val:
            address_parts.append(val)
    customer_address = ", ".join(address_parts) if address_parts else None

    customer_name = (
        payload.get("shipping_address", {}) or {}
    ).get("name") or f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip() or "Shopify Customer"

    customer_email = payload.get("email") or customer.get("email")
    total_price = float(payload.get("total_price", 0))
    order_name = payload.get("name", shopify_order_id)
    note = payload.get("note")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id FROM orders WHERE shopify_order_id=%s", (shopify_order_id,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return {"status": "already_exists"}

    cur.execute("""
        INSERT INTO orders
            (order_number, customer_name, customer_email, customer_address,
             total_amount, status, fulfillment_status, shopify_order_id, notes)
        VALUES (%s, %s, %s, %s, %s, 'pending', 'unfulfilled', %s, %s)
        RETURNING id
    """, (order_name, customer_name, customer_email, customer_address,
          total_price, shopify_order_id, note))
    order_id = cur.fetchone()["id"]

    for line_item in payload.get("line_items", []):
        variant_title = line_item.get("variant_title") or line_item.get("title", "")
        price = float(line_item.get("price", 0))
        qty = int(line_item.get("quantity", 1))
        cur.execute("""
            SELECT id FROM products
            WHERE name ILIKE %s OR sku ILIKE %s
            LIMIT 1
        """, (f"%{variant_title}%", f"%{variant_title}%"))
        product_row = cur.fetchone()
        if product_row:
            cur.execute("""
                INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                VALUES (%s, %s, %s, %s)
            """, (order_id, product_row["id"], qty, price))

    conn.commit()
    cur.close()
    conn.close()
    return {"status": "created", "order_id": order_id}


# ── Dashboard ─────────────────────────────────────────────────────────────────

@app.get("/dashboard/summary")
def get_dashboard_summary():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COALESCE(SUM(total_amount), 0) as total FROM orders WHERE status != 'cancelled'")
    total_revenue = float(cur.fetchone()["total"])

    cur.execute("SELECT COUNT(*) as cnt FROM orders")
    total_orders = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM products")
    total_products = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM suppliers")
    total_suppliers = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM orders WHERE status = 'pending'")
    pending_orders = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM products WHERE stock_quantity <= 10")
    low_stock_count = cur.fetchone()["cnt"]

    cur.execute("""
        SELECT COALESCE(SUM(total_amount), 0) as rev
        FROM orders
        WHERE DATE_TRUNC('month', created_at) = DATE_TRUNC('month', NOW())
          AND status != 'cancelled'
    """)
    revenue_this_month = float(cur.fetchone()["rev"])

    cur.execute("""
        SELECT COUNT(*) as cnt FROM orders
        WHERE DATE_TRUNC('month', created_at) = DATE_TRUNC('month', NOW())
    """)
    orders_this_month = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM orders WHERE fulfillment_status='unfulfilled' AND status NOT IN ('cancelled')")
    unfulfilled_orders = cur.fetchone()["cnt"]

    cur.close()
    conn.close()

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "total_products": total_products,
        "total_suppliers": total_suppliers,
        "pending_orders": pending_orders,
        "low_stock_count": low_stock_count,
        "revenue_this_month": revenue_this_month,
        "orders_this_month": orders_this_month,
        "unfulfilled_orders": unfulfilled_orders,
    }


@app.get("/dashboard/recent-orders")
def get_recent_orders(limit: Optional[int] = Query(10)):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT %s", (limit,))
    orders = [row_to_dict(r) for r in cur.fetchall()]
    for o in orders:
        o["items"] = []
    cur.close()
    conn.close()
    return orders


@app.get("/dashboard/low-stock")
def get_low_stock_products():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.*, s.name as supplier_name
        FROM products p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE p.stock_quantity <= 10
        ORDER BY p.stock_quantity ASC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.get("/dashboard/order-status-breakdown")
def get_order_status_breakdown():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT status, COUNT(*) as count
        FROM orders
        GROUP BY status
        ORDER BY count DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"status": r["status"], "count": r["count"]} for r in rows]


@app.get("/dashboard/revenue-by-month")
def get_revenue_by_month():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT
            TO_CHAR(DATE_TRUNC('month', created_at), 'YYYY-MM') as month,
            COALESCE(SUM(total_amount), 0) as revenue,
            COUNT(*) as order_count
        FROM orders
        WHERE status != 'cancelled'
          AND created_at >= NOW() - INTERVAL '12 months'
        GROUP BY DATE_TRUNC('month', created_at)
        ORDER BY DATE_TRUNC('month', created_at) ASC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"month": r["month"], "revenue": float(r["revenue"]), "order_count": r["order_count"]} for r in rows]


# ── Saved Links ───────────────────────────────────────────────────────────────

def detect_platform(url: str) -> str:
    url_lower = url.lower()
    if "aliexpress.com" in url_lower or "ali.express" in url_lower:
        return "aliexpress"
    if "tiktok.com" in url_lower:
        return "tiktok"
    if "facebook.com" in url_lower or "fb.com" in url_lower or "instagram.com" in url_lower:
        return "facebook"
    return "other"


class SaveLinkInput(BaseModel):
    url: str
    title: Optional[str] = None
    notes: Optional[str] = None


class UpdateLinkInput(BaseModel):
    title: Optional[str] = None
    notes: Optional[str] = None


@app.get("/links")
def list_links(platform: Optional[str] = Query(None)):
    conn = get_connection()
    cur = conn.cursor()
    query = "SELECT * FROM saved_links WHERE 1=1"
    params = []
    if platform:
        query += " AND platform = %s"
        params.append(platform)
    query += " ORDER BY saved_at DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.post("/links", status_code=201)
def save_link(data: SaveLinkInput):
    platform = detect_platform(data.url)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO saved_links (url, platform, title, notes)
        VALUES (%s, %s, %s, %s) RETURNING *
    """, (data.url, platform, data.title, data.notes))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return row_to_dict(row)


@app.patch("/links/{link_id}")
def update_link(link_id: int, data: UpdateLinkInput):
    conn = get_connection()
    cur = conn.cursor()
    updates = []
    params = []
    if data.title is not None:
        updates.append("title=%s")
        params.append(data.title)
    if data.notes is not None:
        updates.append("notes=%s")
        params.append(data.notes)
    if not updates:
        cur.execute("SELECT * FROM saved_links WHERE id=%s", (link_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="Link not found")
        return row_to_dict(row)
    params.append(link_id)
    cur.execute(f"UPDATE saved_links SET {', '.join(updates)} WHERE id=%s RETURNING *", params)
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Link not found")
    return row_to_dict(row)


@app.delete("/links/{link_id}", status_code=204)
def delete_link(link_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM saved_links WHERE id=%s RETURNING id", (link_id,))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Link not found")


@app.get("/links/stats")
def get_link_stats():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT platform, COUNT(*) as count
        FROM saved_links
        GROUP BY platform
        ORDER BY count DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"platform": r["platform"], "count": r["count"]} for r in rows]
