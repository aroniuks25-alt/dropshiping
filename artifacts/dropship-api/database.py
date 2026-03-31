import os
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is required")


def get_connection():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            website TEXT,
            contact_email TEXT,
            contact_phone TEXT,
            country TEXT,
            notes TEXT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            sku TEXT NOT NULL UNIQUE,
            description TEXT,
            cost_price NUMERIC(10,2) NOT NULL DEFAULT 0,
            sell_price NUMERIC(10,2) NOT NULL DEFAULT 0,
            stock_quantity INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
            supplier_url TEXT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

    cur.execute("""
        ALTER TABLE products ADD COLUMN IF NOT EXISTS supplier_url TEXT
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id SERIAL PRIMARY KEY,
            order_number TEXT NOT NULL UNIQUE,
            customer_name TEXT NOT NULL,
            customer_email TEXT,
            customer_address TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            total_amount NUMERIC(10,2) NOT NULL DEFAULT 0,
            notes TEXT,
            shopify_order_id TEXT,
            fulfillment_status TEXT NOT NULL DEFAULT 'unfulfilled',
            tracking_number TEXT,
            tracking_company TEXT,
            fulfilled_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

    cur.execute("""
        ALTER TABLE orders ADD COLUMN IF NOT EXISTS shopify_order_id TEXT
    """)
    cur.execute("""
        ALTER TABLE orders ADD COLUMN IF NOT EXISTS fulfillment_status TEXT NOT NULL DEFAULT 'unfulfilled'
    """)
    cur.execute("""
        ALTER TABLE orders ADD COLUMN IF NOT EXISTS tracking_number TEXT
    """)
    cur.execute("""
        ALTER TABLE orders ADD COLUMN IF NOT EXISTS tracking_company TEXT
    """)
    cur.execute("""
        ALTER TABLE orders ADD COLUMN IF NOT EXISTS fulfilled_at TIMESTAMPTZ
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id SERIAL PRIMARY KEY,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
            quantity INTEGER NOT NULL DEFAULT 1,
            unit_price NUMERIC(10,2) NOT NULL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS saved_links (
            id SERIAL PRIMARY KEY,
            url TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT 'other',
            title TEXT,
            notes TEXT,
            saved_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS shopify_settings (
            id SERIAL PRIMARY KEY,
            store_url TEXT NOT NULL,
            access_token TEXT NOT NULL,
            webhook_secret TEXT,
            connected_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

    conn.commit()
    cur.close()
    conn.close()


def seed_data():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) as cnt FROM suppliers")
    row = cur.fetchone()
    if row["cnt"] > 0:
        cur.close()
        conn.close()
        return

    cur.execute("""
        INSERT INTO suppliers (name, website, contact_email, contact_phone, country, notes)
        VALUES
            ('AliSupply Co.', 'https://alisupply.example.com', 'contact@alisupply.example.com', '+1-555-0101', 'China', 'Reliable electronics supplier with fast turnaround.'),
            ('NordGoods', 'https://nordgoods.example.com', 'orders@nordgoods.example.com', '+46-555-0202', 'Sweden', 'Premium lifestyle and home goods.'),
            ('TechWholesale', 'https://techwholesale.example.com', 'sales@techwholesale.example.com', '+1-555-0303', 'United States', 'Domestic supplier for tech accessories.')
        RETURNING id
    """)
    supplier_ids = [row["id"] for row in cur.fetchall()]

    cur.execute("""
        INSERT INTO products (name, sku, description, cost_price, sell_price, stock_quantity, status, supplier_id, supplier_url)
        VALUES
            ('Wireless Earbuds Pro', 'WEP-001', 'High-quality wireless earbuds with active noise cancellation.', 12.50, 49.99, 150, 'active', %s, 'https://www.aliexpress.com/item/1005006789123456.html'),
            ('Portable Charger 20000mAh', 'PC-002', 'Slim portable power bank with fast charging support.', 8.00, 29.99, 200, 'active', %s, 'https://www.aliexpress.com/item/1005004567891234.html'),
            ('Smart Watch Band', 'SWB-003', 'Comfortable silicone replacement band for smartwatches.', 2.50, 12.99, 8, 'active', %s, NULL),
            ('Bamboo Desk Organizer', 'BDO-004', 'Eco-friendly bamboo desktop organizer with multiple compartments.', 6.00, 24.99, 75, 'active', %s, NULL),
            ('LED Ring Light 10 inch', 'LRL-005', 'Dimmable LED ring light for content creators and video calls.', 9.00, 34.99, 0, 'out_of_stock', %s, 'https://www.amazon.com/dp/B08EXAMPLE123'),
            ('Laptop Stand Adjustable', 'LSA-006', 'Ergonomic aluminum laptop stand with adjustable height.', 11.00, 39.99, 60, 'active', %s, NULL)
    """, (
        supplier_ids[0], supplier_ids[0], supplier_ids[2],
        supplier_ids[1], supplier_ids[0], supplier_ids[2]
    ))

    cur.execute("""
        INSERT INTO orders (order_number, customer_name, customer_email, customer_address, status, total_amount, fulfillment_status)
        VALUES
            ('ORD-0001', 'Alice Johnson', 'alice@example.com', '123 Main St, New York, NY 10001', 'delivered', 79.98, 'fulfilled'),
            ('ORD-0002', 'Bob Martinez', 'bob@example.com', '456 Oak Ave, Los Angeles, CA 90001', 'shipped', 49.99, 'fulfilled'),
            ('ORD-0003', 'Carol White', 'carol@example.com', '789 Pine Rd, Chicago, IL 60601', 'processing', 42.98, 'unfulfilled'),
            ('ORD-0004', 'David Lee', 'david@example.com', '321 Elm St, Houston, TX 77001', 'pending', 34.99, 'unfulfilled'),
            ('ORD-0005', 'Emma Davis', 'emma@example.com', '654 Maple Dr, Phoenix, AZ 85001', 'delivered', 62.97, 'fulfilled')
        RETURNING id
    """)
    order_ids = [row["id"] for row in cur.fetchall()]

    cur.execute("SELECT id FROM products LIMIT 6")
    product_ids = [row["id"] for row in cur.fetchall()]

    cur.execute("""
        INSERT INTO order_items (order_id, product_id, quantity, unit_price)
        VALUES
            (%s, %s, 1, 49.99),
            (%s, %s, 1, 29.99),
            (%s, %s, 1, 49.99),
            (%s, %s, 2, 12.99),
            (%s, %s, 1, 29.99),
            (%s, %s, 1, 34.99),
            (%s, %s, 1, 49.99),
            (%s, %s, 1, 12.99),
            (%s, %s, 1, 24.99)
    """, (
        order_ids[0], product_ids[0],
        order_ids[0], product_ids[1],
        order_ids[1], product_ids[0],
        order_ids[2], product_ids[2],
        order_ids[2], product_ids[1],
        order_ids[3], product_ids[5],
        order_ids[4], product_ids[0],
        order_ids[4], product_ids[2],
        order_ids[4], product_ids[3],
    ))

    conn.commit()
    cur.close()
    conn.close()
