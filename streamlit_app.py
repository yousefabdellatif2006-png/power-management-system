import os
import sqlite3
from datetime import datetime
import pandas as pd
import streamlit as st
from werkzeug.security import generate_password_hash, check_password_hash

st.set_page_config(page_title="POWER Management System", page_icon="⚡", layout="wide")

st.markdown("""
<style>
    .stApp, [data-testid="stAppViewContainer"] {
        direction: rtl;
        text-align: right;
    }

    section[data-testid="stSidebar"] {
        position: relative !important;
        right: 0 !important;
        left: auto !important;
        direction: rtl;
        text-align: right;
        min-width: 260px !important;
        max-width: 260px !important;
        width: 260px !important;
    }

    section[data-testid="stMain"], [data-testid="stMain"] {
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
        margin: 0 !important;
    }

    [data-testid="stMainBlockContainer"] {
        padding-right: 2rem !important;
        padding-left: 2rem !important;
        max-width: 100% !important;
    }

    section[data-testid="stSidebar"] .stRadio label p {
        font-size: 18px !important;
        font-weight: 700 !important;
        padding: 4px 0 !important;
    }
    section[data-testid="stSidebar"] h1 {
        font-size: 24px !important;
    }
    section[data-testid="stSidebar"] p, section[data-testid="stSidebar"] button {
        font-size: 16px !important;
    }

    .stDataFrame, .stTable { direction: rtl; }
    [data-testid="stMetric"] {
        direction: rtl;
        text-align: right;
    }
</style>
""", unsafe_allow_html=True)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "power.db")

USERS = [
    ("admin", "Admin", "manager"),
    ("yousef", "Yousef", "employee"),
    ("anton", "Anton", "employee"),
    ("boly", "Boly", "employee"),
    ("fady", "Fady", "employee"),
]

def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = connect_db()
    schema = """
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, sku TEXT UNIQUE, name TEXT NOT NULL, category TEXT DEFAULT 'إكسسوارات', cost REAL NOT NULL DEFAULT 0, price REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS offers(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price REAL NOT NULL DEFAULT 0, active INTEGER DEFAULT 1, notes TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS offer_items(id INTEGER PRIMARY KEY, offer_id INTEGER NOT NULL REFERENCES offers(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL DEFAULT 1, UNIQUE(offer_id, product_id));
    CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL DEFAULT 0, UNIQUE(user_id,product_id));
    CREATE TABLE IF NOT EXISTS stock_moves(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), product_id INTEGER NOT NULL REFERENCES products(id), move_type TEXT NOT NULL, quantity INTEGER NOT NULL, note TEXT, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, notes TEXT);
    CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, invoice_no TEXT UNIQUE NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), customer_id INTEGER REFERENCES customers(id), customer_name TEXT, total REAL NOT NULL, paid REAL NOT NULL, payment_method TEXT NOT NULL, notes TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL, unit_price REAL NOT NULL, unit_cost REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS purchases(id INTEGER PRIMARY KEY, supplier TEXT NOT NULL, product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL, unit_cost REAL NOT NULL, total REAL NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id), notes TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL, amount REAL NOT NULL, category TEXT, notes TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL, details TEXT, created_at TEXT NOT NULL);
    """
    conn.executescript(schema)
    for username, name, role in USERS:
        row = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO users(username,name,role,password_hash) VALUES(?,?,?,?)",
                (username, name, role, generate_password_hash("Power@123")),
            )
        else:
            conn.execute("UPDATE users SET name=?, role=? WHERE username=?", (name, role, username))
    conn.commit()
    conn.close()

init_db()

def money(n):
    return f"{float(n or 0):,.2f} ج.م"

def audit_log_action(conn, user_id, action, details=""):
    conn.execute(
        "INSERT INTO audit(user_id,action,details,created_at) VALUES(?,?,?,?)",
        (user_id, action, details, datetime.now().isoformat(timespec="seconds")),
    )

def adjust_stock(conn, user_id, product_id, delta):
    row = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (user_id, product_id)).fetchone()
    if row:
        conn.execute("UPDATE stock SET quantity=quantity+? WHERE user_id=? AND product_id=?", (delta, user_id, product_id))
    else:
        conn.execute("INSERT INTO stock(user_id,product_id,quantity) VALUES(?,?,?)", (user_id, product_id, max(0, delta)))

def get_current_user():
    uid = st.session_state.get("user_id")
    if not uid:
        return None
    conn = connect_db()
    u = conn.execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
    conn.close()
    return dict(u) if u else None

# ---------------- شاشة تسجيل الدخول ----------------
me = get_current_user()
if not me:
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.title("⚡ POWER Management System")
        st.subheader("تسجيل الدخول")
        with st.form("login_form"):
            username = st.text_input("اسم المستخدم").strip().lower()
            password = st.text_input("كلمة المرور", type="password")
            submitted = st.form_submit_button("دخول", use_container_width=True)
            if submitted:
                conn = connect_db()
                u = conn.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
                if u and check_password_hash(u["password_hash"], password):
                    st.session_state["user_id"] = u["id"]
                    audit_log_action(conn, u["id"], "تسجيل دخول", u["name"])
                    conn.commit()
                    conn.close()
                    st.rerun()
                else:
                    conn.close()
                    st.error("اسم المستخدم أو كلمة المرور غير صحيحة.")
    st.stop()

is_manager = me["role"] == "manager"

# ---------------- القائمة الجانبية ----------------
with st.sidebar:
    st.title("⚡ POWER System")
    st.markdown(f"**مرحباً، {me['name']}** ({'مدير' if is_manager else 'موظف'})")
    st.divider()

    pages = [
        "📊 لوحة التحكم",
        "🛒 المبيعات",
        "🎁 العروض والباقات",
        "📦 المخزون والعُهد",
        "🏷️ المنتجات",
        "💸 المصروفات",
        "📈 التقارير",
    ]
    if is_manager:
        pages.insert(4, "🚚 المشتريات")
        pages.extend(["👥 الفريق", "🛡️ سجل التدقيق"])
    pages.append("🔑 تغيير كلمة المرور")

    choice = st.radio("القائمة الرئيسية", pages)
    st.divider()
    if st.button("🚪 تسجيل الخروج", use_container_width=True):
        st.session_state.clear()
        st.rerun()

conn = connect_db()

# ---------------- 1. لوحة التحكم ----------------
if choice == "📊 لوحة التحكم":
    st.header("📊 لوحة التحكم والملخص المالي")
    sales = conn.execute("SELECT COALESCE(SUM(total),0) total, COALESCE(SUM(paid),0) paid, COUNT(*) count FROM sales").fetchone()
    costs = conn.execute("SELECT COALESCE(SUM(si.quantity*si.unit_cost),0) cost FROM sale_items si JOIN sales s ON s.id=si.sale_id").fetchone()["cost"]
    expenses = conn.execute("SELECT COALESCE(SUM(amount),0) n FROM expenses").fetchone()["n"]
    stock_value = conn.execute("SELECT COALESCE(SUM(st.quantity*p.cost),0) n FROM stock st JOIN products p ON p.id=st.product_id").fetchone()["n"]
    purchases_total = conn.execute("SELECT COALESCE(SUM(total),0) n FROM purchases").fetchone()["n"]
    profit = float(sales["total"]) - float(costs) - float(expenses)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("إجمالي المبيعات", money(sales["total"]), f"{sales['count']} فاتورة")
    c2.metric("صافي الربح", money(profit))
    c3.metric("قيمة المخزون الحالي", money(stock_value))
    c4.metric("إجمالي المصروفات", money(expenses))

    c5, c6 = st.columns(2)
    c5.metric("المحصّل الفعلي من المبيعات", money(sales["paid"]))
    c6.metric("إجمالي المشتريات", money(purchases_total))

    st.divider()
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("مبيعات الفريق")
        by_user = conn.execute("""SELECT u.name AS الموظف, COALESCE(SUM(s.total),0) AS الإجمالي, COUNT(s.id) AS عدد_الفواتير
            FROM users u LEFT JOIN sales s ON s.user_id=u.id GROUP BY u.id ORDER BY الإجمالي DESC""").fetchall()
        st.dataframe(pd.DataFrame([dict(r) for r in by_user]), use_container_width=True, hide_index=True)

    with col_b:
        st.subheader("⚠️ تنبيهات نقص المخزون (3 قطع أو أقل)")
        low = conn.execute("""SELECT p.name AS المنتج, u.name AS الموظف, st.quantity AS الكمية
            FROM stock st JOIN products p ON p.id=st.product_id JOIN users u ON u.id=st.user_id
            WHERE st.quantity<=3 ORDER BY st.quantity""").fetchall()
        if low:
            st.dataframe(pd.DataFrame([dict(r) for r in low]), use_container_width=True, hide_index=True)
        else:
            st.success("لا يوجد نقص في المخزون حالياً.")

    st.subheader("آخر 8 فواتير مبيعات")
    recent = conn.execute("""SELECT s.invoice_no AS رقم_الفاتورة, u.name AS البائع, s.customer_name AS العميل,
        s.total AS الإجمالي, s.paid AS المدفوع, s.payment_method AS طريقة_الدفع, s.created_at AS التاريخ
        FROM sales s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC LIMIT 8""").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in recent]), use_container_width=True, hide_index=True)

# ---------------- 2. المبيعات (تسجيل + تعديل + حذف) ----------------
elif choice == "🛒 المبيعات":
    st.header("🛒 تسجيل وإدارة المبيعات")
    sale_mode = st.radio("نوع البيع", ["منتج فردي", "عرض / باكدج"], horizontal=True)

    if sale_mode == "منتج فردي":
        inventory = conn.execute("""SELECT st.product_id, st.quantity, p.name, p.price, p.cost
            FROM stock st JOIN products p ON p.id=st.product_id
            WHERE st.user_id=? AND st.quantity>0 ORDER BY p.name""", (me["id"],)).fetchall()

        with st.expander("➕ تسجيل فاتورة بيع منتج", expanded=True):
            if not inventory:
                st.warning("لا توجد منتجات متاحة في عهدتك الحالية. اطلب عهدة من المدير.")
            else:
                inv_map = {f"{r['name']} (متاح: {r['quantity']} | السعر: {r['price']} ج.م)": dict(r) for r in inventory}
                selected_label = st.selectbox("اختر المنتج من عهدتك", list(inv_map.keys()))
                selected_item = inv_map[selected_label]

                with st.form("sale_form"):
                    c1, c2, c3 = st.columns(3)
                    qty = c1.number_input("الكمية", min_value=1, max_value=int(selected_item["quantity"]), value=1, step=1)
                    unit_price = c2.number_input("سعر البيع للقطعة", min_value=0.0, value=float(selected_item["price"]), step=5.0)
                    total_calc = qty * unit_price
                    paid = c3.number_input(f"المبلغ المدفوع (الإجمالي: {total_calc:,.2f})", min_value=0.0, value=float(total_calc), step=5.0)

                    c4, c5, c6 = st.columns(3)
                    cname = c4.text_input("اسم العميل (اختياري)").strip()
                    phone = c5.text_input("هاتف العميل (اختياري)").strip()
                    pay_method = c6.selectbox("طريقة الدفع", ["كاش", "إنستاباي", "فودافون كاش", "تحويل بنكي", "آجل"])
                    notes = st.text_input("ملاحظات")

                    if st.form_submit_button("تأكيد وحفظ الفاتورة", use_container_width=True):
                        try:
                            if paid > total_calc:
                                st.error("المبلغ المدفوع لا يمكن أن يكون أكبر من الإجمالي.")
                            else:
                                customer_id = None
                                if cname:
                                    c = conn.execute("SELECT id FROM customers WHERE name=? AND COALESCE(phone,'')=COALESCE(?, '')", (cname, phone)).fetchone()
                                    if c:
                                        customer_id = c["id"]
                                    else:
                                        cur_c = conn.execute("INSERT INTO customers(name,phone) VALUES(?,?)", (cname, phone))
                                        customer_id = cur_c.lastrowid

                                invoice = "PWR-" + datetime.now().strftime("%y%m%d%H%M%S%f")[:17]
                                now = datetime.now().isoformat(timespec="seconds")
                                cur_s = conn.execute(
                                    """INSERT INTO sales(invoice_no,user_id,customer_id,customer_name,total,paid,payment_method,notes,created_at)
                                    VALUES(?,?,?,?,?,?,?,?,?)""",
                                    (invoice, me["id"], customer_id, cname, total_calc, paid, pay_method, notes, now),
                                )
                                sid = cur_s.lastrowid
                                conn.execute(
                                    "INSERT INTO sale_items(sale_id,product_id,quantity,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                                    (sid, selected_item["product_id"], qty, unit_price, selected_item["cost"]),
                                )
                                adjust_stock(conn, me["id"], selected_item["product_id"], -qty)
                                conn.execute(
                                    "INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                    (me["id"], selected_item["product_id"], "بيع", qty, invoice, me["id"], now),
                                )
                                audit_log_action(conn, me["id"], "تسجيل بيع", f"{invoice} - {selected_item['name']} x{qty}")
                                conn.commit()
                                st.success(f"تم تسجيل الفاتورة {invoice} بنجاح.")
                                st.rerun()
                        except Exception as e:
                            conn.rollback()
                            st.error(f"حدث خطأ أثناء الحفظ: {e}")

    else:
        active_offers = conn.execute("SELECT * FROM offers WHERE active=1 ORDER BY name").fetchall()
        with st.expander("🎁 تسجيل فاتورة بيع عرض / باكدج", expanded=True):
            if not active_offers:
                st.warning("لا توجد عروض مفعّلة حالياً.")
            else:
                offer_map = {f"{o['name']} (السعر: {o['price']} ج.م)": dict(o) for o in active_offers}
                sel_offer_label = st.selectbox("اختر العرض", list(offer_map.keys()))
                sel_offer = offer_map[sel_offer_label]

                comp_rows = conn.execute("""SELECT oi.product_id, oi.quantity AS req_qty, p.name, p.cost, p.price,
                    COALESCE((SELECT quantity FROM stock WHERE user_id=? AND product_id=oi.product_id), 0) AS my_stock
                    FROM offer_items oi JOIN products p ON p.id=oi.product_id WHERE oi.offer_id=?""", (me["id"], sel_offer["id"])).fetchall()

                if not comp_rows:
                    st.error("هذا العرض لا يحتوي على منتجات.")
                else:
                    max_bundles = min(int(r["my_stock"] // r["req_qty"]) for r in comp_rows)
                    comp_summary = " + ".join([f"{r['name']} (×{r['req_qty']} | متاح بعهدتك: {r['my_stock']})" for r in comp_rows])
                    st.info(f"**مكونات العرض:** {comp_summary} — **أقصى كمية متاحة بعهدتك:** {max_bundles}")

                    if max_bundles <= 0:
                        st.error("عهدتك الحالية لا تكفي لتنفيذ هذا العرض.")
                    else:
                        with st.form("offer_sale_form"):
                            c1, c2, c3 = st.columns(3)
                            b_qty = c1.number_input("عدد الباكدجات", min_value=1, max_value=max_bundles, value=1, step=1)
                            b_price = c2.number_input("سعر الباكدج الواحد", min_value=0.0, value=float(sel_offer["price"]), step=5.0)
                            total_calc = b_qty * b_price
                            paid = c3.number_input(f"المبلغ المدفوع (الإجمالي: {total_calc:,.2f})", min_value=0.0, value=float(total_calc), step=5.0)

                            c4, c5, c6 = st.columns(3)
                            cname = c4.text_input("اسم العميل (اختياري)").strip()
                            phone = c5.text_input("هاتف العميل (اختياري)").strip()
                            pay_method = c6.selectbox("طريقة الدفع", ["كاش", "إنستاباي", "فودافون كاش", "تحويل بنكي", "آجل"])
                            notes = st.text_input("ملاحظات")

                            if st.form_submit_button("تأكيد وحفظ فاتورة العرض", use_container_width=True):
                                try:
                                    if paid > total_calc:
                                        st.error("المبلغ المدفوع لا يمكن أن يكون أكبر من الإجمالي.")
                                    else:
                                        customer_id = None
                                        if cname:
                                            c = conn.execute("SELECT id FROM customers WHERE name=? AND COALESCE(phone,'')=COALESCE(?, '')", (cname, phone)).fetchone()
                                            if c:
                                                customer_id = c["id"]
                                            else:
                                                cur_c = conn.execute("INSERT INTO customers(name,phone) VALUES(?,?)", (cname, phone))
                                                customer_id = cur_c.lastrowid

                                        invoice = "PWR-" + datetime.now().strftime("%y%m%d%H%M%S%f")[:17]
                                        now = datetime.now().isoformat(timespec="seconds")
                                        full_note = f"عرض: {sel_offer['name']} (×{b_qty})" + (f" - {notes}" if notes else "")
                                        cur_s = conn.execute(
                                            """INSERT INTO sales(invoice_no,user_id,customer_id,customer_name,total,paid,payment_method,notes,created_at)
                                            VALUES(?,?,?,?,?,?,?,?,?)""",
                                            (invoice, me["id"], customer_id, cname, total_calc, paid, pay_method, full_note, now),
                                        )
                                        sid = cur_s.lastrowid

                                        std_sum = sum(float(r["price"]) * int(r["req_qty"]) for r in comp_rows)
                                        for r in comp_rows:
                                            deduct_qty = int(r["req_qty"]) * int(b_qty)
                                            if std_sum > 0:
                                                ratio = (float(r["price"]) * int(r["req_qty"])) / std_sum
                                                allocated_unit_price = (b_price * ratio) / int(r["req_qty"])
                                            else:
                                                allocated_unit_price = b_price / sum(int(x["req_qty"]) for x in comp_rows)

                                            conn.execute(
                                                "INSERT INTO sale_items(sale_id,product_id,quantity,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                                                (sid, r["product_id"], deduct_qty, allocated_unit_price, r["cost"]),
                                            )
                                            adjust_stock(conn, me["id"], r["product_id"], -deduct_qty)
                                            conn.execute(
                                                "INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                                (me["id"], r["product_id"], "بيع ضمن عرض", deduct_qty, f"{invoice} ({sel_offer['name']})", me["id"], now),
                                            )

                                        audit_log_action(conn, me["id"], "تسجيل بيع عرض", f"{invoice} - {sel_offer['name']} x{b_qty}")
                                        conn.commit()
                                        st.success(f"تم تسجيل فاتورة العرض {invoice} وخصم مكوناتها بنجاح.")
                                        st.rerun()
                                except Exception as e:
                                    conn.rollback()
                                    st.error(f"حدث خطأ أثناء الحفظ: {e}")

    st.subheader("سجل الفواتير")
    rows = conn.execute("""SELECT s.id, s.invoice_no AS الفاتورة, u.name AS البائع, s.user_id, s.customer_name AS العميل,
        s.total AS الإجمالي, s.paid AS المدفوع, s.payment_method AS الدفع, s.notes AS ملاحظات, s.created_at AS التاريخ
        FROM sales s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC""").fetchall()
    if rows:
        df_s = pd.DataFrame([dict(r) for r in rows]).drop(columns=["id", "user_id"])
        st.dataframe(df_s, use_container_width=True, hide_index=True)

        # لوحة تعديل أو حذف فاتورة
        editable_sales = [dict(r) for r in rows if is_manager or r["user_id"] == me["id"]]
        if editable_sales:
            with st.expander("✏️ تعديل أو 🗑️ حذف فاتورة بيع"):
                s_map = {f"{r['الفاتورة']} | البائع: {r['البائع']} | {money(r['الإجمالي'])} | {r['التاريخ']}": r for r in editable_sales}
                sel_s_lbl = st.selectbox("اختر الفاتورة", list(s_map.keys()))
                s_obj = s_map[sel_s_lbl]
                s_items = conn.execute("SELECT si.*, p.name FROM sale_items si JOIN products p ON p.id=si.product_id WHERE si.sale_id=?", (s_obj["id"],)).fetchall()

                col_ed, col_del = st.columns([3, 1])
                with col_ed:
                    with st.form("edit_sale_form"):
                        ec1, ec2, ec3 = st.columns(3)
                        new_cust = ec1.text_input("اسم العميل", value=s_obj["العميل"] or "").strip()
                        new_paid = ec2.number_input("المبلغ المدفوع", min_value=0.0, max_value=float(s_obj["الإجمالي"]), value=float(s_obj["المدفوع"]), step=5.0)
                        methods = ["كاش", "إنستاباي", "فودافون كاش", "تحويل بنكي", "آجل"]
                        m_idx = methods.index(s_obj["الدفع"]) if s_obj["الدفع"] in methods else 0
                        new_method = ec3.selectbox("طريقة الدفع", methods, index=m_idx)

                        # لو فاتورة منتج واحد، نسمح بتعديل الكمية والسعر مع ضبط المخزون تلقائياً
                        single_item = dict(s_items[0]) if len(s_items) == 1 else None
                        if single_item:
                            sc1, sc2 = st.columns(2)
                            curr_st = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (s_obj["user_id"], single_item["product_id"])).fetchone()
                            max_q = int(single_item["quantity"]) + (int(curr_st["quantity"]) if curr_st else 0)
                            new_qty = sc1.number_input(f"الكمية ({single_item['name']})", min_value=1, max_value=max(1, max_q), value=int(single_item["quantity"]), step=1)
                            new_uprice = sc2.number_input("سعر القطعة", min_value=0.0, value=float(single_item["unit_price"]), step=5.0)
                        new_notes = st.text_input("ملاحظات", value=s_obj["ملاحظات"] or "")

                        if st.form_submit_button("💾 حفظ التعديلات", use_container_width=True):
                            try:
                                new_total = float(s_obj["الإجمالي"])
                                if single_item:
                                    diff_qty = int(new_qty) - int(single_item["quantity"])
                                    adjust_stock(conn, s_obj["user_id"], single_item["product_id"], -diff_qty)
                                    new_total = float(new_qty) * float(new_uprice)
                                    conn.execute("UPDATE sale_items SET quantity=?, unit_price=? WHERE id=?", (new_qty, new_uprice, single_item["id"]))
                                    if new_paid > new_total:
                                        new_paid = new_total
                                conn.execute("UPDATE sales SET customer_name=?, total=?, paid=?, payment_method=?, notes=? WHERE id=?",
                                             (new_cust, new_total, new_paid, new_method, new_notes, s_obj["id"]))
                                audit_log_action(conn, me["id"], "تعديل فاتورة بيع", s_obj["الفاتورة"])
                                conn.commit()
                                st.success("تم تعديل الفاتورة وتحديث المخزون والحسابات.")
                                st.rerun()
                            except Exception as e:
                                conn.rollback()
                                st.error(f"تعذر التعديل: {e}")

                with col_del:
                    st.write("**حذف الفاتورة نهائياً:**")
                    st.caption("سيتم إرجاع الكميات لعهدة البائع تلقائياً.")
                    if st.button("🗑️ حذف الفاتورة", type="primary", use_container_width=True, key="del_sale_btn"):
                        try:
                            now = datetime.now().isoformat(timespec="seconds")
                            for it in s_items:
                                adjust_stock(conn, s_obj["user_id"], it["product_id"], int(it["quantity"]))
                                conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                             (s_obj["user_id"], it["product_id"], "حذف / مرتجع فاتورة", it["quantity"], s_obj["الفاتورة"], me["id"], now))
                            conn.execute("DELETE FROM sales WHERE id=?", (s_obj["id"],))
                            audit_log_action(conn, me["id"], "حذف فاتورة بيع", s_obj["الفاتورة"])
                            conn.commit()
                            st.success("تم حذف الفاتورة وإرجاع البضاعة.")
                            st.rerun()
                        except Exception as e:
                            conn.rollback()
                            st.error(f"خطأ: {e}")

# ---------------- 3. العروض والباقات (إنشاء + تعديل + حذف) ----------------
elif choice == "🎁 العروض والباقات":
    st.header("🎁 العروض والباقات")

    if is_manager:
        with st.expander("➕ إنشاء عرض / باكدج جديد", expanded=True):
            prods = conn.execute("SELECT id, name, cost, price FROM products ORDER BY name").fetchall()
            if not prods:
                st.warning("أضف المنتجات أولاً من قائمة (المنتجات).")
            else:
                prod_map = {f"{p['name']} (تكلفة: {p['cost']} | بيع: {p['price']})": dict(p) for p in prods}
                selected_names = st.multiselect("اختر المنتجات الداخلة في العرض", list(prod_map.keys()))

                if selected_names:
                    with st.form("create_offer_form"):
                        c1, c2 = st.columns(2)
                        offer_name = c1.text_input("اسم العرض (مثال: باكدج المحفظة والشنطة)").strip()
                        offer_price = c2.number_input("سعر بيع العرض الإجمالي (ج.م)", min_value=0.0, value=0.0, step=10.0)
                        offer_notes = st.text_input("وصف أو ملاحظات العرض (اختياري)").strip()

                        st.markdown("**حدد كمية كل منتج داخل العرض الواحد:**")
                        qty_inputs = {}
                        total_cost_preview = 0.0
                        total_orig_preview = 0.0
                        cols = st.columns(min(3, len(selected_names)))
                        for idx, label in enumerate(selected_names):
                            p_item = prod_map[label]
                            q = cols[idx % len(cols)].number_input(f"كمية ({p_item['name']})", min_value=1, value=1, step=1, key=f"oq_{p_item['id']}")
                            qty_inputs[p_item["id"]] = q
                            total_cost_preview += float(p_item["cost"]) * q
                            total_orig_preview += float(p_item["price"]) * q

                        st.caption(f"إجمالي تكلفة مكونات العرض: {money(total_cost_preview)} | إجمالي سعرهم الفردي: {money(total_orig_preview)}")

                        if st.form_submit_button("حفظ وتفعيل العرض", use_container_width=True):
                            if not offer_name or offer_price <= 0:
                                st.error("اكتب اسم العرض وسعر بيع أكبر من صفر.")
                            else:
                                try:
                                    now = datetime.now().isoformat(timespec="seconds")
                                    cur_o = conn.execute(
                                        "INSERT INTO offers(name, price, active, notes, created_at) VALUES(?,?,1,?,?)",
                                        (offer_name, offer_price, offer_notes, now),
                                    )
                                    oid = cur_o.lastrowid
                                    for pid, q in qty_inputs.items():
                                        conn.execute("INSERT INTO offer_items(offer_id, product_id, quantity) VALUES(?,?,?)", (oid, pid, q))
                                    audit_log_action(conn, me["id"], "إضافة عرض", f"{offer_name} ({offer_price} ج.م)")
                                    conn.commit()
                                    st.success("تم إنشاء العرض وتفعيله بنجاح.")
                                    st.rerun()
                                except Exception:
                                    conn.rollback()
                                    st.error("تعذر حفظ العرض؛ تأكد أن اسم العرض غير مكرر.")

    st.subheader("العروض المتاحة")
    offers_list = conn.execute("SELECT * FROM offers ORDER BY active DESC, id DESC").fetchall()
    if not offers_list:
        st.info("لا توجد عروض مسجلة حتى الآن.")
    else:
        for o in offers_list:
            items = conn.execute("""SELECT p.name, p.cost, p.price, oi.quantity
                FROM offer_items oi JOIN products p ON p.id=oi.product_id WHERE oi.offer_id=?""", (o["id"],)).fetchall()
            comp_str = " + ".join([f"{it['name']} (×{it['quantity']})" for it in items])
            o_cost = sum(float(it["cost"]) * int(it["quantity"]) for it in items)
            o_profit = float(o["price"]) - o_cost

            c1, c2, c3, c4, c5 = st.columns([3, 3, 2, 1.5, 1.5])
            c1.write(f"**{o['name']}** {'🟢' if o['active'] else '🔴 موقوف'}\n\n{comp_str}")
            c2.write(f"سعر العرض: **{money(o['price'])}**\n\nالتكلفة: {money(o_cost)} | الربح: **{money(o_profit)}**")
            c3.write(o["notes"] or "-")
            if is_manager:
                if c4.button("تفعيل / إيقاف", key=f"off_tog_{o['id']}"):
                    conn.execute("UPDATE offers SET active=? WHERE id=?", (0 if o["active"] else 1, o["id"]))
                    audit_log_action(conn, me["id"], "تغيير حالة عرض", o["name"])
                    conn.commit()
                    st.rerun()
                if c5.button("🗑️ حذف", key=f"off_del_{o['id']}"):
                    conn.execute("DELETE FROM offers WHERE id=?", (o["id"],))
                    audit_log_action(conn, me["id"], "حذف عرض", o["name"])
                    conn.commit()
                    st.rerun()
            st.divider()

        if is_manager:
            with st.expander("✏️ تعديل سعر أو بيانات عرض"):
                off_map = {o["name"]: dict(o) for o in offers_list}
                sel_off_edit = st.selectbox("اختر العرض للتعديل", list(off_map.keys()))
                o_obj = off_map[sel_off_edit]
                with st.form("edit_offer_form"):
                    ec1, ec2 = st.columns(2)
                    new_oname = ec1.text_input("اسم العرض", value=o_obj["name"]).strip()
                    new_oprice = ec2.number_input("سعر العرض (ج.م)", min_value=0.0, value=float(o_obj["price"]), step=10.0)
                    new_onotes = st.text_input("ملاحظات", value=o_obj["notes"] or "").strip()
                    if st.form_submit_button("💾 حفظ تعديل العرض", use_container_width=True):
                        if new_oname and new_oprice > 0:
                            try:
                                conn.execute("UPDATE offers SET name=?, price=?, notes=? WHERE id=?", (new_oname, new_oprice, new_onotes, o_obj["id"]))
                                audit_log_action(conn, me["id"], "تعديل عرض", new_oname)
                                conn.commit()
                                st.success("تم تعديل العرض.")
                                st.rerun()
                            except Exception:
                                conn.rollback()
                                st.error("اسم العرض مستخدم بالفعل.")

# ---------------- 4. المخزون والعهد (تسليم + تعديل رصيد + سحب عهدة) ----------------
elif choice == "📦 المخزون والعُهد":
    st.header("📦 المخزون وتوزيع العُهد")
    if is_manager:
        with st.expander("📤 تسليم عهدة لموظف من مخزون Admin", expanded=True):
            emps = conn.execute("SELECT id, name FROM users WHERE role='employee' AND active=1 ORDER BY name").fetchall()
            prods = conn.execute("SELECT id, name FROM products ORDER BY name").fetchall()
            if emps and prods:
                emp_map = {e["name"]: e["id"] for e in emps}
                prod_map = {p["name"]: p["id"] for p in prods}
                with st.form("stock_assign_form"):
                    c1, c2, c3 = st.columns(3)
                    sel_emp = c1.selectbox("الموظف", list(emp_map.keys()))
                    sel_prod = c2.selectbox("المنتج", list(prod_map.keys()))
                    qty = c3.number_input("الكمية", min_value=1, value=1, step=1)
                    note = st.text_input("ملاحظة")
                    if st.form_submit_button("تسليم العهدة", use_container_width=True):
                        uid, pid = emp_map[sel_emp], prod_map[sel_prod]
                        source = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (me["id"], pid)).fetchone()
                        if not source or source["quantity"] < qty:
                            st.error("الكمية غير كافية في مخزون Admin. سجّل المشتريات أولاً.")
                        else:
                            try:
                                adjust_stock(conn, me["id"], pid, -qty)
                                adjust_stock(conn, uid, pid, qty)
                                now = datetime.now().isoformat(timespec="seconds")
                                conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                             (me["id"], pid, "صرف عهدة لموظف", qty, note, me["id"], now))
                                conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                             (uid, pid, "استلام عهدة", qty, note, me["id"], now))
                                audit_log_action(conn, me["id"], "تسليم عهدة", f"user={uid}, product={pid}, qty={qty}")
                                conn.commit()
                                st.success("تم تسجيل وتسليم العهدة بنجاح.")
                                st.rerun()
                            except Exception as e:
                                conn.rollback()
                                st.error(f"تعذر تسجيل العهدة: {e}")

    st.subheader("أرصدة المخزون الحالية لكل فرد")
    rows = conn.execute("""SELECT st.id, st.user_id, st.product_id, u.name AS صاحب_العهدة, u.role, p.sku AS الكود, p.name AS المنتج, st.quantity AS الكمية
        FROM stock st JOIN products p ON p.id=st.product_id JOIN users u ON u.id=st.user_id
        ORDER BY u.name, p.name""").fetchall()
    if rows:
        df_st = pd.DataFrame([dict(r) for r in rows]).drop(columns=["id", "user_id", "product_id", "role"])
        st.dataframe(df_st, use_container_width=True, hide_index=True)

        if is_manager:
            with st.expander("✏️ تعديل رصيد عهدة أو 🗑️ إرجاع عهدة للمخزن الرئيسي"):
                st_map = {f"{r['صاحب_العهدة']} - {r['المنتج']} (الرصيد: {r['الكمية']})": dict(r) for r in rows}
                sel_st_lbl = st.selectbox("اختر السجل", list(st_map.keys()))
                st_obj = st_map[sel_st_lbl]

                c_ed, c_ret = st.columns([2, 1])
                with c_ed:
                    with st.form("edit_stock_form"):
                        new_q = st.number_input("الكمية الصحيحة (جرد فعلي)", min_value=0, value=int(st_obj["الكمية"]), step=1)
                        reason = st.text_input("سبب التعديل", value="تسوية جرد")
                        if st.form_submit_button("💾 تحديث الرصيد", use_container_width=True):
                            diff = int(new_q) - int(st_obj["الكمية"])
                            conn.execute("UPDATE stock SET quantity=? WHERE id=?", (new_q, st_obj["id"]))
                            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                         (st_obj["user_id"], st_obj["product_id"], "تسوية رصيد", diff, reason, me["id"], datetime.now().isoformat(timespec="seconds")))
                            audit_log_action(conn, me["id"], "تعديل رصيد مخزون", f"{st_obj['صاحب_العهدة']} - {st_obj['المنتج']} -> {new_q}")
                            conn.commit()
                            st.success("تم تعديل الرصيد.")
                            st.rerun()

                with c_ret:
                    if st_obj["role"] == "employee" and int(st_obj["الكمية"]) > 0:
                        st.write("**سحب العهدة بالكامل:**")
                        st.caption("يرجع الكمية من الموظف إلى مخزون Admin.")
                        if st.button("↩️ إرجاع للمخزن الرئيسي", use_container_width=True):
                            q_back = int(st_obj["الكمية"])
                            conn.execute("UPDATE stock SET quantity=0 WHERE id=?", (st_obj["id"],))
                            adjust_stock(conn, me["id"], st_obj["product_id"], q_back)
                            now = datetime.now().isoformat(timespec="seconds")
                            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                         (st_obj["user_id"], st_obj["product_id"], "مرتجع عهدة للمدير", q_back, "", me["id"], now))
                            audit_log_action(conn, me["id"], "سحب عهدة", f"{st_obj['صاحب_العهدة']} - {st_obj['المنتج']} ({q_back})")
                            conn.commit()
                            st.success("تم إرجاع العهدة لمخزون Admin.")
                            st.rerun()

# ---------------- 5. المشتريات (تسجيل + تعديل + حذف) ----------------
elif choice == "🚚 المشتريات" and is_manager:
    st.header("🚚 المشتريات وإضافة البضاعة للمخزن الرئيسي")
    prods = conn.execute("SELECT id, name, cost FROM products ORDER BY name").fetchall()
    with st.expander("➕ تسجيل فاتورة شراء جديدة", expanded=True):
        if not prods:
            st.warning("أضف المنتجات أولاً من قائمة (المنتجات).")
        else:
            prod_map = {f"{p['name']} (التكلفة الحالية: {p['cost']} ج.م)": dict(p) for p in prods}
            with st.form("purchase_form"):
                c1, c2 = st.columns(2)
                supplier = c1.text_input("اسم المورد").strip()
                sel_p = c2.selectbox("المنتج", list(prod_map.keys()))
                c3, c4 = st.columns(2)
                qty = c3.number_input("الكمية المشتراة", min_value=1, value=1, step=1)
                unit_cost = c4.number_input("سعر شراء القطعة", min_value=0.0, value=float(prod_map[sel_p]["cost"]), step=5.0)
                notes = st.text_input("ملاحظات")
                if st.form_submit_button("حفظ الشراء وإضافة للمخزون", use_container_width=True):
                    if not supplier:
                        st.error("اكتب اسم المورد.")
                    else:
                        try:
                            p_obj = prod_map[sel_p]
                            pid = p_obj["id"]
                            total = qty * unit_cost
                            row = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (me["id"], pid)).fetchone()
                            adjust_stock(conn, me["id"], pid, qty)

                            current_qty = int(row["quantity"]) if row else 0
                            old_cost = float(p_obj["cost"])
                            new_cost = ((current_qty * old_cost) + (qty * unit_cost)) / (current_qty + qty) if (current_qty + qty) else unit_cost
                            conn.execute("UPDATE products SET cost=? WHERE id=?", (new_cost, pid))

                            now = datetime.now().isoformat(timespec="seconds")
                            conn.execute("INSERT INTO purchases(supplier,product_id,quantity,unit_cost,total,created_by,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                                         (supplier, pid, qty, unit_cost, total, me["id"], notes, now))
                            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                                         (me["id"], pid, "شراء بضاعة", qty, f"المورد: {supplier}", me["id"], now))
                            audit_log_action(conn, me["id"], "تسجيل مشتريات", f"{supplier} - {p_obj['name']} x{qty} - {total:.2f}")
                            conn.commit()
                            st.success("تم تسجيل الشراء وتحديث متوسط التكلفة وإضافة الكمية لمخزون Admin.")
                            st.rerun()
                        except Exception as e:
                            conn.rollback()
                            st.error(f"تعذر تسجيل الشراء: {e}")

    rows = conn.execute("""SELECT pu.id, pu.product_id, pu.created_by, pu.supplier AS المورد, p.name AS المنتج, pu.quantity AS الكمية,
        pu.unit_cost AS تكلفة_القطعة, pu.total AS الإجمالي, u.name AS بواسطة, pu.notes AS ملاحظات, pu.created_at AS التاريخ
        FROM purchases pu JOIN products p ON p.id=pu.product_id JOIN users u ON u.id=pu.created_by ORDER BY pu.id DESC""").fetchall()
    if rows:
        st.dataframe(pd.DataFrame([dict(r) for r in rows]).drop(columns=["id", "product_id", "created_by"]), use_container_width=True, hide_index=True)

        with st.expander("✏️ تعديل أو 🗑️ حذف فاتورة شراء"):
            pu_map = {f"{r['المنتج']} (×{r['الكمية']}) | المورد: {r['المورد']} | {money(r['الإجمالي'])} | {r['التاريخ']}": dict(r) for r in rows}
            sel_pu_lbl = st.selectbox("اختر فاتورة الشراء", list(pu_map.keys()))
            pu_obj = pu_map[sel_pu_lbl]

            col_ep, col_dp = st.columns([3, 1])
            with col_ep:
                with st.form("edit_purchase_form"):
                    ec1, ec2, ec3 = st.columns(3)
                    new_sup = ec1.text_input("المورد", value=pu_obj["المورد"]).strip()
                    new_pqty = ec2.number_input("الكمية", min_value=1, value=int(pu_obj["الكمية"]), step=1)
                    new_pcost = ec3.number_input("تكلفة القطعة", min_value=0.0, value=float(pu_obj["تكلفة_القطعة"]), step=5.0)
                    new_pnotes = st.text_input("ملاحظات", value=pu_obj["ملاحظات"] or "")
                    if st.form_submit_button("💾 حفظ التعديل", use_container_width=True):
                        diff_q = int(new_pqty) - int(pu_obj["الكمية"])
                        curr_st = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (pu_obj["created_by"], pu_obj["product_id"])).fetchone()
                        if diff_q < 0 and (not curr_st or curr_st["quantity"] + diff_q < 0):
                            st.error("لا يمكن تقليل الكمية لأن جزءاً منها تم بيعه أو تسليمه كعهدة.")
                        else:
                            adjust_stock(conn, pu_obj["created_by"], pu_obj["product_id"], diff_q)
                            new_ptotal = float(new_pqty) * float(new_pcost)
                            conn.execute("UPDATE purchases SET supplier=?, quantity=?, unit_cost=?, total=?, notes=? WHERE id=?",
                                         (new_sup, new_pqty, new_pcost, new_ptotal, new_pnotes, pu_obj["id"]))
                            audit_log_action(conn, me["id"], "تعديل فاتورة شراء", f"{pu_obj['المنتج']} ({new_sup})")
                            conn.commit()
                            st.success("تم تعديل فاتورة الشراء والمخزون.")
                            st.rerun()

            with col_dp:
                st.write("**حذف الشراء:**")
                if st.button("🗑️ حذف الفاتورة", type="primary", use_container_width=True, key="del_pur_btn"):
                    curr_st = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (pu_obj["created_by"], pu_obj["product_id"])).fetchone()
                    if not curr_st or curr_st["quantity"] < pu_obj["الكمية"]:
                        st.error("لا يمكن الحذف لأن جزءاً من البضاعة خرج من المخزن.")
                    else:
                        adjust_stock(conn, pu_obj["created_by"], pu_obj["product_id"], -int(pu_obj["الكمية"]))
                        conn.execute("DELETE FROM purchases WHERE id=?", (pu_obj["id"],))
                        audit_log_action(conn, me["id"], "حذف فاتورة شراء", f"{pu_obj['المنتج']} x{pu_obj['الكمية']}")
                        conn.commit()
                        st.success("تم حذف فاتورة الشراء وخصم الكمية.")
                        st.rerun()

# ---------------- 6. المنتجات (إضافة + تعديل + حذف) ----------------
elif choice == "🏷️ المنتجات":
    st.header("🏷️ قائمة المنتجات")
    if is_manager:
        with st.expander("➕ إضافة منتج جديد"):
            with st.form("product_form"):
                c1, c2, c3 = st.columns(3)
                sku = c1.text_input("كود المنتج SKU (اختياري)").strip() or None
                name = c2.text_input("اسم المنتج").strip()
                category = c3.text_input("التصنيف", value="إكسسوارات").strip()
                c4, c5 = st.columns(2)
                cost = c4.number_input("التكلفة المبدئية", min_value=0.0, value=0.0, step=5.0)
                price = c5.number_input("سعر البيع", min_value=0.0, value=0.0, step=5.0)
                if st.form_submit_button("إضافة المنتج", use_container_width=True):
                    if not name:
                        st.error("اسم المنتج مطلوب.")
                    else:
                        try:
                            conn.execute("INSERT INTO products(sku,name,category,cost,price,created_at) VALUES(?,?,?,?,?,?)",
                                         (sku, name, category, cost, price, datetime.now().isoformat(timespec="seconds")))
                            audit_log_action(conn, me["id"], "إضافة منتج", name)
                            conn.commit()
                            st.success("تمت إضافة المنتج.")
                            st.rerun()
                        except Exception:
                            conn.rollback()
                            st.error("تعذر إضافة المنتج؛ تأكد أن كود المنتج غير مكرر.")

    items = conn.execute("SELECT id, sku AS الكود, name AS اسم_المنتج, category AS التصنيف, cost AS التكلفة, price AS سعر_البيع FROM products ORDER BY name").fetchall()
    if items:
        st.dataframe(pd.DataFrame([dict(r) for r in items]).drop(columns=["id"]), use_container_width=True, hide_index=True)

        if is_manager:
            with st.expander("✏️ تعديل أو 🗑️ حذف منتج"):
                pr_map = {f"{r['اسم_المنتج']} ({r['الكود'] or 'بدون كود'})": dict(r) for r in items}
                sel_pr_lbl = st.selectbox("اختر المنتج", list(pr_map.keys()))
                pr_obj = pr_map[sel_pr_lbl]

                col_epr, col_dpr = st.columns([3, 1])
                with col_epr:
                    with st.form("edit_product_form"):
                        ec1, ec2, ec3 = st.columns(3)
                        new_sku = ec1.text_input("الكود SKU", value=pr_obj["الكود"] or "").strip() or None
                        new_pname = ec2.text_input("اسم المنتج", value=pr_obj["اسم_المنتج"]).strip()
                        new_cat = ec3.text_input("التصنيف", value=pr_obj["التصنيف"] or "إكسسوارات").strip()
                        ec4, ec5 = st.columns(2)
                        new_cost = ec4.number_input("التكلفة", min_value=0.0, value=float(pr_obj["التكلفة"]), step=5.0)
                        new_price = ec5.number_input("سعر البيع", min_value=0.0, value=float(pr_obj["سعر_البيع"]), step=5.0)
                        if st.form_submit_button("💾 حفظ تعديل المنتج", use_container_width=True):
                            if not new_pname:
                                st.error("اسم المنتج مطلوب.")
                            else:
                                try:
                                    conn.execute("UPDATE products SET sku=?, name=?, category=?, cost=?, price=? WHERE id=?",
                                                 (new_sku, new_pname, new_cat, new_cost, new_price, pr_obj["id"]))
                                    audit_log_action(conn, me["id"], "تعديل منتج", new_pname)
                                    conn.commit()
                                    st.success("تم تحديث بيانات المنتج.")
                                    st.rerun()
                                except Exception:
                                    conn.rollback()
                                    st.error("تعذر التعديل؛ تأكد أن الكود غير مكرر.")

                with col_dpr:
                    st.write("**حذف المنتج:**")
                    if st.button("🗑️ حذف المنتج", type="primary", use_container_width=True, key="del_prod_btn"):
                        try:
                            conn.execute("DELETE FROM products WHERE id=?", (pr_obj["id"],))
                            audit_log_action(conn, me["id"], "حذف منتج", pr_obj["اسم_المنتج"])
                            conn.commit()
                            st.success("تم حذف المنتج.")
                            st.rerun()
                        except Exception:
                            conn.rollback()
                            st.error("لا يمكن حذف المنتج لارتباطه بفواتير أو مخزون مسجل.")

# ---------------- 7. المصروفات (تسجيل + تعديل + حذف) ----------------
elif choice == "💸 المصروفات":
    st.header("💸 المصروفات")
    with st.expander("➕ تسجيل مصروف جديد", expanded=True):
        with st.form("expense_form"):
            c1, c2, c3 = st.columns(3)
            title = c1.text_input("بند المصروف").strip()
            amount = c2.number_input("المبلغ", min_value=0.0, value=0.0, step=10.0)
            category = c3.selectbox("التصنيف", ["عام", "شحن وتوصيل", "مواصلات", "تسويق", "تشغيل", "أخرى"])
            notes = st.text_input("ملاحظات")
            if st.form_submit_button("حفظ المصروف", use_container_width=True):
                if not title or amount <= 0:
                    st.error("اكتب بند المصروف ومبلغ أكبر من صفر.")
                else:
                    conn.execute("INSERT INTO expenses(user_id,title,amount,category,notes,created_at) VALUES(?,?,?,?,?,?)",
                                 (me["id"], title, amount, category, notes, datetime.now().isoformat(timespec="seconds")))
                    audit_log_action(conn, me["id"], "إضافة مصروف", title)
                    conn.commit()
                    st.success("تم تسجيل المصروف.")
                    st.rerun()

    rows = conn.execute("""SELECT e.id, e.user_id, e.title AS البند, e.amount AS المبلغ, e.category AS التصنيف,
        u.name AS الموظف, e.notes AS ملاحظات, e.created_at AS التاريخ
        FROM expenses e JOIN users u ON u.id=e.user_id ORDER BY e.id DESC""").fetchall()
    if rows:
        st.dataframe(pd.DataFrame([dict(r) for r in rows]).drop(columns=["id", "user_id"]), use_container_width=True, hide_index=True)

        editable_exp = [dict(r) for r in rows if is_manager or r["user_id"] == me["id"]]
        if editable_exp:
            with st.expander("✏️ تعديل أو 🗑️ حذف مصروف"):
                ex_map = {f"{r['البند']} | {money(r['المبلغ'])} | {r['الموظف']} | {r['التاريخ']}": r for r in editable_exp}
                sel_ex_lbl = st.selectbox("اختر المصروف", list(ex_map.keys()))
                ex_obj = ex_map[sel_ex_lbl]

                col_eex, col_dex = st.columns([3, 1])
                with col_eex:
                    with st.form("edit_exp_form"):
                        ec1, ec2, ec3 = st.columns(3)
                        new_etitle = ec1.text_input("بند المصروف", value=ex_obj["البند"]).strip()
                        new_eamt = ec2.number_input("المبلغ", min_value=0.1, value=float(ex_obj["المبلغ"]), step=10.0)
                        cats = ["عام", "شحن وتوصيل", "مواصلات", "تسويق", "تشغيل", "أخرى"]
                        c_idx = cats.index(ex_obj["التصنيف"]) if ex_obj["التصنيف"] in cats else 0
                        new_ecat = ec3.selectbox("التصنيف", cats, index=c_idx)
                        new_enotes = st.text_input("ملاحظات", value=ex_obj["ملاحظات"] or "")
                        if st.form_submit_button("💾 حفظ تعديل المصروف", use_container_width=True):
                            if new_etitle:
                                conn.execute("UPDATE expenses SET title=?, amount=?, category=?, notes=? WHERE id=?",
                                             (new_etitle, new_eamt, new_ecat, new_enotes, ex_obj["id"]))
                                audit_log_action(conn, me["id"], "تعديل مصروف", new_etitle)
                                conn.commit()
                                st.success("تم تعديل المصروف.")
                                st.rerun()

                with col_dex:
                    st.write("**حذف المصروف:**")
                    if st.button("🗑️ حذف المصروف", type="primary", use_container_width=True, key="del_exp_btn"):
                        conn.execute("DELETE FROM expenses WHERE id=?", (ex_obj["id"],))
                        audit_log_action(conn, me["id"], "حذف مصروف", ex_obj["البند"])
                        conn.commit()
                        st.success("تم حذف المصروف.")
                        st.rerun()

# ---------------- 8. التقارير ----------------
elif choice == "📈 التقارير":
    st.header("📈 تقارير ربحية المنتجات (شاملة المبيعات الفردية والعروض)")
    rows = conn.execute("""SELECT p.name AS المنتج, SUM(si.quantity) AS الكمية_المباعة,
        SUM(si.quantity*si.unit_price) AS الإيرادات, SUM(si.quantity*si.unit_cost) AS التكلفة,
        SUM(si.quantity*(si.unit_price-si.unit_cost)) AS مجمل_الربح
        FROM sale_items si JOIN products p ON p.id=si.product_id GROUP BY p.id ORDER BY الإيرادات DESC""").fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if not df.empty:
        st.bar_chart(df.set_index("المنتج")[["الإيرادات", "مجمل_الربح"]])

# ---------------- 9. الفريق (مدير فقط) ----------------
elif choice == "👥 الفريق" and is_manager:
    st.header("👥 إدارة فريق العمل")
    with st.expander("➕ إضافة موظف جديد"):
        with st.form("add_emp"):
            c1, c2, c3 = st.columns(3)
            uname = c1.text_input("اسم الدخول (إنجليزي بدون مسافات)").strip().lower()
            ename = c2.text_input("الاسم الظاهر").strip()
            epass = c3.text_input("كلمة المرور (8 أحرف على الأقل)", type="password")
            if st.form_submit_button("إنشاء الحساب"):
                if not uname or not uname.replace("_", "").isalnum() or not ename or len(epass) < 8:
                    st.error("تأكد من صحة البيانات وأن كلمة المرور 8 أحرف على الأقل.")
                else:
                    try:
                        conn.execute("INSERT INTO users(username,name,role,password_hash,active) VALUES(?,?,?,?,1)",
                                     (uname, ename, "employee", generate_password_hash(epass)))
                        audit_log_action(conn, me["id"], "إضافة موظف", f"{ename} ({uname})")
                        conn.commit()
                        st.success("تم إنشاء حساب الموظف.")
                        st.rerun()
                    except Exception:
                        conn.rollback()
                        st.error("اسم الدخول مستخدم بالفعل.")

    users_list = conn.execute("SELECT id, name, username, role, active FROM users ORDER BY CASE WHEN role='manager' THEN 0 ELSE 1 END, name").fetchall()
    for u in users_list:
        col1, col2, col3, col4 = st.columns([3, 2, 2, 3])
        col1.write(f"**{u['name']}** (`{u['username']}`)")
        col2.write("مدير" if u["role"] == "manager" else "موظف")
        col3.write("🟢 نشط" if u["active"] else "🔴 موقوف")
        if u["role"] == "employee":
            if col4.button("تفعيل / إيقاف", key=f"tog_{u['id']}"):
                conn.execute("UPDATE users SET active=? WHERE id=?", (0 if u["active"] else 1, u["id"]))
                audit_log_action(conn, me["id"], "تغيير حالة موظف", u["username"])
                conn.commit()
                st.rerun()

# ---------------- 10. سجل التدقيق (مدير فقط) ----------------
elif choice == "🛡️ سجل التدقيق" and is_manager:
    st.header("🛡️ سجل حركات النظام (Audit Log)")
    rows = conn.execute("SELECT a.created_at AS التوقيت, u.name AS المستخدم, a.action AS العملية, a.details AS التفاصيل FROM audit a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 200").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 11. تغيير كلمة المرور ----------------
elif choice == "🔑 تغيير كلمة المرور":
    st.header("🔑 تغيير كلمة المرور")
    with st.form("chg_pass"):
        old_p = st.text_input("كلمة المرور الحالية", type="password")
        new_p = st.text_input("كلمة المرور الجديدة (8 أحرف على الأقل)", type="password")
        if st.form_submit_button("تحديث كلمة المرور"):
            if not check_password_hash(me["password_hash"], old_p) or len(new_p) < 8:
                st.error("كلمة المرور الحالية غير صحيحة أو الجديدة أقل من 8 أحرف.")
            else:
                conn.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new_p), me["id"]))
                audit_log_action(conn, me["id"], "تغيير كلمة المرور")
                conn.commit()
                st.success("تم تغيير كلمة المرور بنجاح.")

conn.close()
