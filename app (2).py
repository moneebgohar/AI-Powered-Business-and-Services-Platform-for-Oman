import os
import sqlite3
from datetime import datetime, date
from contextlib import contextmanager

import pandas as pd
import streamlit as st

try:
    from groq import Groq
except ImportError:
    Groq = None

APP_TITLE = "Oman Business Hub"
DB_PATH = os.getenv("DB_PATH", "oman_business_hub.db")
CURRENCY = "OMR"

st.set_page_config(page_title=APP_TITLE, page_icon="🇴🇲", layout="wide")

# ------------------------- Database -------------------------
@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_name TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT,
            phone TEXT,
            email TEXT,
            wilayat TEXT,
            description TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('Product','Service')),
            name TEXT NOT NULL,
            description TEXT,
            price REAL NOT NULL DEFAULT 0,
            available INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY(business_id) REFERENCES businesses(id)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            customer_phone TEXT,
            quantity INTEGER NOT NULL DEFAULT 1,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'New',
            payment_status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(business_id) REFERENCES businesses(id),
            FOREIGN KEY(listing_id) REFERENCES listings(id)
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            customer_phone TEXT,
            booking_date TEXT NOT NULL,
            booking_time TEXT,
            notes TEXT,
            status TEXT NOT NULL DEFAULT 'Requested',
            created_at TEXT NOT NULL,
            FOREIGN KEY(business_id) REFERENCES businesses(id),
            FOREIGN KEY(listing_id) REFERENCES listings(id)
        );
        """)

def query_df(sql, params=()):
    with db() as conn:
        return pd.read_sql_query(sql, conn, params=params)

def execute(sql, params=()):
    with db() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid

def money(value):
    return f"{float(value or 0):,.3f} OMR"

init_db()

# ------------------------- Language / helpers -------------------------
lang = st.sidebar.selectbox("Language / اللغة", ["English", "العربية"])
rtl = lang == "العربية"
T = {
    "Dashboard": "لوحة المعلومات" if rtl else "Dashboard",
    "Business profile": "ملف النشاط التجاري" if rtl else "Business profile",
    "Listings": "المنتجات والخدمات" if rtl else "Products & services",
    "Customer order": "طلب العميل" if rtl else "Customer order",
    "Bookings": "الحجوزات" if rtl else "Bookings",
    "AI assistant": "المساعد الذكي" if rtl else "AI assistant",
    "Manage requests": "إدارة الطلبات" if rtl else "Manage requests",
    "About": "حول التطبيق" if rtl else "About",
}
if rtl:
    st.markdown("""
    <style>
    html, body, [class*="css"], .stMarkdown, label, p { direction: rtl; text-align: right; }
    </style>
    """, unsafe_allow_html=True)

st.sidebar.title("🇴🇲 Oman Business Hub")
page = st.sidebar.radio("Menu / القائمة", list(T.keys()), format_func=lambda x: T[x])
st.sidebar.caption("Prototype MVP • Currency: OMR")

businesses = query_df("SELECT * FROM businesses ORDER BY name")
business_options = {f"{r['name']} — {r['wilayat'] or 'Oman'} (ID {r['id']})": int(r['id'])
                    for _, r in businesses.iterrows()}

# ------------------------- Dashboard -------------------------
if page == "Dashboard":
    st.title("🇴🇲 Oman Business Hub")
    st.subheader("AI-powered business and services platform")
    if businesses.empty:
        st.info("Welcome! Start by creating a business profile in the Business profile section.")
    else:
        total_businesses = len(businesses)
        listings = query_df("SELECT * FROM listings")
        orders = query_df("SELECT * FROM orders")
        bookings = query_df("SELECT * FROM bookings")
        revenue = float(orders.loc[orders["payment_status"] == "Paid", "total"].sum()) if not orders.empty else 0
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Businesses", total_businesses)
        c2.metric("Products / services", len(listings))
        c3.metric("Orders", len(orders))
        c4.metric("Paid revenue", money(revenue))
        st.divider()
        left, right = st.columns(2)
        with left:
            st.markdown("#### Recent orders")
            if orders.empty:
                st.caption("No orders yet.")
            else:
                st.dataframe(orders.sort_values("created_at", ascending=False).head(10),
                             use_container_width=True, hide_index=True)
        with right:
            st.markdown("#### Booking requests")
            if bookings.empty:
                st.caption("No booking requests yet.")
            else:
                st.dataframe(bookings.sort_values("created_at", ascending=False).head(10),
                             use_container_width=True, hide_index=True)
        if not orders.empty:
            st.markdown("#### Order totals by status")
            summary = orders.groupby("status", as_index=False)["total"].sum()
            st.bar_chart(summary.set_index("status"))
        st.caption("Demo analytics are based on records entered into this application.")

# ------------------------- Business profile -------------------------
elif page == "Business profile":
    st.title(T[page])
    with st.form("business_form", clear_on_submit=True):
        owner = st.text_input("Owner / contact person *")
        name = st.text_input("Business name *")
        category = st.selectbox("Business category", [
            "Retail", "Restaurant / Cafe", "Tourism", "Healthcare", "Education",
            "Professional services", "Home services", "Other"
        ])
        col1, col2 = st.columns(2)
        with col1:
            phone = st.text_input("Phone number")
            email = st.text_input("Email")
        with col2:
            wilayat = st.text_input("Wilayat / Governorate", placeholder="e.g. Salalah, Dhofar")
        description = st.text_area("Business description")
        submitted = st.form_submit_button("Save business profile", type="primary")
        if submitted:
            if not owner.strip() or not name.strip():
                st.error("Please enter the owner/contact person and business name.")
            else:
                execute("""INSERT INTO businesses
                    (owner_name,name,category,phone,email,wilayat,description,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (owner.strip(), name.strip(), category, phone.strip(), email.strip(),
                     wilayat.strip(), description.strip(), datetime.now().isoformat(timespec="seconds")))
                st.success("Business profile created successfully.")
                st.rerun()
    st.divider()
    st.subheader("Registered businesses")
    current = query_df("SELECT id,name,owner_name,category,phone,email,wilayat,created_at FROM businesses")
    st.dataframe(current, use_container_width=True, hide_index=True)

# ------------------------- Listings -------------------------
elif page == "Listings":
    st.title(T[page])
    if businesses.empty:
        st.warning("Create a business profile first.")
    else:
        selected_label = st.selectbox("Select business", list(business_options))
        business_id = business_options[selected_label]
        with st.form("listing_form", clear_on_submit=True):
            kind = st.radio("Listing type", ["Product", "Service"], horizontal=True)
            item_name = st.text_input("Product / service name *")
            description = st.text_area("Description")
            price = st.number_input("Price (OMR)", min_value=0.0, step=0.500, format="%.3f")
            available = st.checkbox("Available for customers", value=True)
            save = st.form_submit_button("Add listing", type="primary")
            if save:
                if not item_name.strip():
                    st.error("Enter a product or service name.")
                else:
                    execute("""INSERT INTO listings
                        (business_id,kind,name,description,price,available,created_at)
                        VALUES (?,?,?,?,?,?,?)""",
                        (business_id, kind, item_name.strip(), description.strip(), price,
                         int(available), datetime.now().isoformat(timespec="seconds")))
                    st.success("Listing added.")
                    st.rerun()
        items = query_df("SELECT id,kind,name,description,price,available FROM listings WHERE business_id=?",
                         (business_id,))
        st.subheader("Your listings")
        if items.empty:
            st.info("No products or services have been added.")
        else:
            st.dataframe(items, use_container_width=True, hide_index=True)
            remove_id = st.number_input("Listing ID to delete", min_value=0, step=1)
            if st.button("Delete listing"):
                if remove_id in items["id"].tolist():
                    execute("DELETE FROM listings WHERE id=? AND business_id=?", (int(remove_id), business_id))
                    st.success("Listing deleted.")
                    st.rerun()
                else:
                    st.error("Select a valid listing ID for this business.")

# ------------------------- Customer order -------------------------
elif page == "Customer order":
    st.title(T[page])
    active = query_df("""SELECT l.*, b.name AS business_name, b.id AS bid
                         FROM listings l JOIN businesses b ON b.id=l.business_id
                         WHERE l.available=1 AND l.kind='Product' ORDER BY b.name,l.name""")
    if active.empty:
        st.info("No products are currently listed.")
    else:
        choices = {f"{r['business_name']} | {r['name']} | {money(r['price'])}": r
                   for _, r in active.iterrows()}
        chosen = st.selectbox("Choose a product", list(choices))
        item = choices[chosen]
        st.write(item["description"] or "No description provided.")
        with st.form("order_form", clear_on_submit=True):
            customer = st.text_input("Customer name *")
            phone = st.text_input("Customer phone")
            quantity = st.number_input("Quantity", min_value=1, max_value=1000, value=1)
            st.write(f"Order total: **{money(float(item['price']) * quantity)}**")
            place = st.form_submit_button("Place order", type="primary")
            if place:
                if not customer.strip():
                    st.error("Enter your name.")
                else:
                    total = float(item["price"]) * int(quantity)
                    execute("""INSERT INTO orders
                        (business_id,listing_id,customer_name,customer_phone,quantity,total,status,payment_status,created_at)
                        VALUES (?,?,?,?,?,?, 'New','Pending',?)""",
                        (int(item["bid"]), int(item["id"]), customer.strip(), phone.strip(),
                         int(quantity), total, datetime.now().isoformat(timespec="seconds")))
                    st.success("Order submitted. The business will contact you to confirm.")
                    st.info("Payment is not collected in this prototype. Use the payment integration section before accepting live payments.")

# ------------------------- Bookings -------------------------
elif page == "Bookings":
    st.title(T[page])
    services = query_df("""SELECT l.*, b.name AS business_name, b.id AS bid
                           FROM listings l JOIN businesses b ON b.id=l.business_id
                           WHERE l.available=1 AND l.kind='Service' ORDER BY b.name,l.name""")
    if services.empty:
        st.info("No services are currently listed.")
    else:
        choices = {f"{r['business_name']} | {r['name']} | {money(r['price'])}": r
                   for _, r in services.iterrows()}
        chosen = st.selectbox("Choose a service", list(choices))
        item = choices[chosen]
        with st.form("booking_form", clear_on_submit=True):
            customer = st.text_input("Customer name *")
            phone = st.text_input("Customer phone")
            booking_date = st.date_input("Preferred date", min_value=date.today())
            booking_time = st.time_input("Preferred time")
            notes = st.text_area("Additional information")
            submit = st.form_submit_button("Request booking", type="primary")
            if submit:
                if not customer.strip():
                    st.error("Enter your name.")
                else:
                    execute("""INSERT INTO bookings
                        (business_id,listing_id,customer_name,customer_phone,booking_date,booking_time,notes,status,created_at)
                        VALUES (?,?,?,?,?,?,?,'Requested',?)""",
                        (int(item["bid"]), int(item["id"]), customer.strip(), phone.strip(),
                         booking_date.isoformat(), booking_time.strftime("%H:%M"), notes.strip(),
                         datetime.now().isoformat(timespec="seconds")))
                    st.success("Booking request submitted. The business will confirm availability.")

# ------------------------- Manage requests -------------------------
elif page == "Manage requests":
    st.title(T[page])
    if businesses.empty:
        st.info("Create a business profile first.")
    else:
        selected_label = st.selectbox("Business", list(business_options))
        business_id = business_options[selected_label]
        st.subheader("Orders")
        orders = query_df("SELECT * FROM orders WHERE business_id=? ORDER BY created_at DESC", (business_id,))
        if orders.empty:
            st.caption("No orders.")
        else:
            st.dataframe(orders, use_container_width=True, hide_index=True)
            order_ids = orders["id"].tolist()
            order_id = st.selectbox("Order ID", order_ids, key="order_id")
            new_status = st.selectbox("Order status", ["New", "Confirmed", "Processing", "Completed", "Cancelled"])
            pay_status = st.selectbox("Payment status", ["Pending", "Paid", "Refunded"])
            if st.button("Update order"):
                execute("UPDATE orders SET status=?,payment_status=? WHERE id=? AND business_id=?",
                        (new_status, pay_status, int(order_id), business_id))
                st.success("Order updated.")
                st.rerun()
        st.divider()
        st.subheader("Bookings")
        bookings = query_df("SELECT * FROM bookings WHERE business_id=? ORDER BY created_at DESC", (business_id,))
        if bookings.empty:
            st.caption("No booking requests.")
        else:
            st.dataframe(bookings, use_container_width=True, hide_index=True)
            booking_id = st.selectbox("Booking ID", bookings["id"].tolist(), key="booking_id")
            booking_status = st.selectbox("Booking status", ["Requested", "Confirmed", "Completed", "Cancelled"])
            if st.button("Update booking"):
                execute("UPDATE bookings SET status=? WHERE id=? AND business_id=?",
                        (booking_status, int(booking_id), business_id))
                st.success("Booking updated.")
                st.rerun()

# ------------------------- AI Assistant -------------------------
elif page == "AI assistant":
    st.title(T[page])
    st.write("Ask general questions about using the platform, small-business operations, or customer services in Oman.")
    st.caption("AI responses require a Groq API key. Do not enter confidential customer, payment, or identity information.")
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    prompt = st.chat_input("Ask in English or Arabic...")
    if prompt:
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        api_key = st.secrets.get("GROQ_API_KEY", os.getenv("GROQ_API_KEY", ""))
        if Groq is None:
            answer = "The Groq package is not installed. Install the requirements.txt dependencies."
        elif not api_key:
            answer = ("AI is not configured yet. Add GROQ_API_KEY to your Streamlit Cloud Secrets "
                      "or local environment variables. You can still use the other modules.")
        else:
            try:
                client = Groq(api_key=api_key, timeout=30.0, max_retries=2)
                messages = [
                    {"role": "system", "content":
                     "You are a helpful bilingual (Arabic and English) assistant for an Oman-focused "
                     "small-business platform. Be clear and practical. Use OMR for currency. "
                     "Do not claim that you can execute payments, confirm bookings, or provide legal/tax advice. "
                     "For regulated or legal matters, advise checking the relevant Omani authority."}
                ] + st.session_state.chat_history[-10:]
                response = client.chat.completions.create(
                    model=st.secrets.get("GROQ_MODEL", os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")),
                    messages=messages,
                    temperature=0.4,
                    max_tokens=700,
                )
                answer = response.choices[0].message.content or "I could not generate a response."
            except Exception as exc:
                answer = f"AI service error: {type(exc).__name__}. Check the GROQ_API_KEY, model name, and outbound API access."
        st.session_state.chat_history.append({"role": "assistant", "content": answer})
        st.rerun()
    if st.button("Clear conversation"):
        st.session_state.chat_history = []
        st.rerun()

# ------------------------- About / payments -------------------------
elif page == "About":
    st.title(T[page])
    st.markdown("""
    **Oman Business Hub** is an MVP demonstration for small businesses.

    ### Included in this version
    - Business profiles and listings
    - Customer product orders
    - Service booking requests
    - Order and booking status management
    - Basic sales and activity analytics
    - Optional bilingual AI assistant

    ### Payment integration — important
    This version does **not** process real payments. Before going live:
    1. Select a payment service provider that supports your Omani business and settlement requirements.
    2. Complete merchant onboarding and obtain production credentials.
    3. Implement the provider's hosted checkout or tokenized payment flow on the server.
    4. Verify payment status using signed server-side webhooks.
    5. Never store card numbers, CVV, or other raw card data in this application.
    6. Test refunds, failed payments, duplicate notifications, and reconciliation.

    ### Production requirements
    - Add secure authentication and role-based authorization before exposing business/customer data.
    - Replace local SQLite with managed PostgreSQL for multi-user production hosting.
    - Add privacy policy, terms, consent, backups, logging, rate limiting, and security testing.
    - Confirm applicable Omani licensing, consumer-protection, tax, privacy, and payment-provider requirements.
    """)
    st.warning("This is a functional prototype, not a production-ready multi-tenant marketplace. Do not use real sensitive customer or payment data.")

st.sidebar.divider()
st.sidebar.caption("Prototype • Do not enter sensitive personal or payment data.")
