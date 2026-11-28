import os
import sqlite3
from datetime import datetime
import pandas as pd
import streamlit as st
from werkzeug.security import generate_password_hash, check_password_hash

st.set_page_config(page_title="POWER Management System", page_icon="⚡", layout="wide")

# تنسيق RTL وضبط تداخل القائمة الجانبية مع المحتوى الرئيسي
st.markdown("""
<style>
    .stApp { direction: rtl; text-align: right; }

    /* تثبيت القائمة الجانبية في اليمين */
    section[data-testid="stSidebar"] {
        right: 0 !important;
        left: auto !important;
        direction: rtl;
        text-align: right;
        min-width: 310px !important;
        max-width: 310px !important;
        width: 310px !important;
    }

    /* إزاحة المحتوى الرئيسي لليسار بمقدار عرض القائمة الجانبية وهي مفتوحة */
    section[data-testid="stSidebar"][aria-expanded="true"] ~ div[data-testid="stAppViewContainer"],
    section[data-testid="stSidebar"][aria-expanded="true"] ~ section.main,
    [data-testid="stAppViewContainer"] {
        margin-right: 310px !important;
        margin-left: 0 !important;
        width: calc(100% - 310px) !important;
    }

    /* إرجاع المحتوى لكامل الشاشة عند إغلاق القائمة الجانبية */
    section[data-testid="stSidebar"][aria-expanded="false"] ~ div[data-testid="stAppViewContainer"],
    section[data-testid="stSidebar"][aria-expanded="false"] ~ section.main {
        margin-right: 0 !important;
        width: 100% !important;
    }

    /* ضبط زرار فتح وإغلاق القائمة الجانبية */
    [data-testid="stSidebarCollapseButton"], [data-testid="collapsedControl"] {
        right: auto !important;
        left: 1rem !important;
    }

    /* تكبير خطوط القائمة الجانبية */
    section[data-testid="stSidebar"] .stRadio label p {
        font-size: 20px !important;
        font-weight: 700 !important;
        padding: 6px 0 !important;
    }
    section[data-testid="stSidebar"] h1 {
        font-size: 26px !important;
    }
    section[data-testid="stSidebar"] p, section[data-testid="stSidebar"] button {
        font-size: 18px !important;
    }

    /* ضبط الجداول والكروت */
    .stDataFrame, .stTable { direction: rtl; }
    [data-testid="stMetric"] {
        direction: rtl;
        text-align: right;
    }

    /* للموبايل والشاشات الصغيرة */
    @media (max-width: 768px) {
        [data-testid="stAppViewContainer"] {
            margin-right: 0 !important;
            width: 100% !important;
        }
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
        "📦 المخزون والعُهد",
        "🏷️ المنتجات",
        "💸 المصروفات",
        "📈 التقارير",
    ]
    if is_manager:
        pages.insert(3, "🚚 المشتريات")
        pages.extend(["👥 الفريق", "🛡️ سجل التدقيق", "⚠️ تصفير البيانات"])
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

# ---------------- 2. المبيعات ----------------
elif choice == "🛒 المبيعات":
    st.header("🛒 تسجيل وعرض المبيعات")
    inventory = conn.execute("""SELECT st.product_id, st.quantity, p.name, p.price, p.cost
        FROM stock st JOIN products p ON p.id=st.product_id
        WHERE st.user_id=? AND st.quantity>0 ORDER BY p.name""", (me["id"],)).fetchall()

    with st.expander("➕ تسجيل فاتورة بيع جديدة", expanded=True):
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
                            conn.execute("UPDATE stock SET quantity=quantity-? WHERE user_id=? AND product_id=?", (qty, me["id"], selected_item["product_id"]))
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

    st.subheader("سجل الفواتير")
    rows = conn.execute("""SELECT s.invoice_no AS الفاتورة, u.name AS البائع, s.customer_name AS العميل,
        s.total AS الإجمالي, s.paid AS المدفوع, s.payment_method AS الدفع, s.notes AS ملاحظات, s.created_at AS التاريخ
        FROM sales s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC""").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 3. المخزون والعهد ----------------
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
                                conn.execute("UPDATE stock SET quantity=quantity-? WHERE user_id=? AND product_id=?", (qty, me["id"], pid))
                                target = conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?", (uid, pid)).fetchone()
                                if target:
                                    conn.execute("UPDATE stock SET quantity=quantity+? WHERE user_id=? AND product_id=?", (qty, uid, pid))
                                else:
                                    conn.execute("INSERT INTO stock(user_id,product_id,quantity) VALUES(?,?,?)", (uid, pid, qty))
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
    rows = conn.execute("""SELECT u.name AS صاحب_العهدة, p.sku AS الكود, p.name AS المنتج, st.quantity AS الكمية
        FROM stock st JOIN products p ON p.id=st.product_id JOIN users u ON u.id=st.user_id
        ORDER BY u.name, p.name""").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 4. المشتريات (مدير فقط) ----------------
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
                            if row:
                                conn.execute("UPDATE stock SET quantity=quantity+? WHERE user_id=? AND product_id=?", (qty, me["id"], pid))
                            else:
                                conn.execute("INSERT INTO stock(user_id,product_id,quantity) VALUES(?,?,?)", (me["id"], pid, qty))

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

    rows = conn.execute("""SELECT pu.supplier AS المورد, p.name AS المنتج, pu.quantity AS الكمية,
        pu.unit_cost AS تكلفة_القطعة, pu.total AS الإجمالي, u.name AS بواسطة, pu.notes AS ملاحظات, pu.created_at AS التاريخ
        FROM purchases pu JOIN products p ON p.id=pu.product_id JOIN users u ON u.id=pu.created_by ORDER BY pu.id DESC""").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 5. المنتجات ----------------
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

    items = conn.execute("SELECT sku AS الكود, name AS اسم_المنتج, category AS التصنيف, cost AS التكلفة, price AS سعر_البيع FROM products ORDER BY name").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in items]), use_container_width=True, hide_index=True)

# ---------------- 6. المصروفات ----------------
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

    rows = conn.execute("""SELECT e.title AS البند, e.amount AS المبلغ, e.category AS التصنيف,
        u.name AS الموظف, e.notes AS ملاحظات, e.created_at AS التاريخ
        FROM expenses e JOIN users u ON u.id=e.user_id ORDER BY e.id DESC""").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 7. التقارير ----------------
elif choice == "📈 التقارير":
    st.header("📈 تقارير ربحية المنتجات")
    rows = conn.execute("""SELECT p.name AS المنتج, SUM(si.quantity) AS الكمية_المباعة,
        SUM(si.quantity*si.unit_price) AS الإيرادات, SUM(si.quantity*si.unit_cost) AS التكلفة,
        SUM(si.quantity*(si.unit_price-si.unit_cost)) AS مجمل_الربح
        FROM sale_items si JOIN products p ON p.id=si.product_id GROUP BY p.id ORDER BY الإيرادات DESC""").fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if not df.empty:
        st.bar_chart(df.set_index("المنتج")[["الإيرادات", "مجمل_الربح"]])

# ---------------- 8. الفريق (مدير فقط) ----------------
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

# ---------------- 9. سجل التدقيق (مدير فقط) ----------------
elif choice == "🛡️ سجل التدقيق" and is_manager:
    st.header("🛡️ سجل حركات النظام (Audit Log)")
    rows = conn.execute("SELECT a.created_at AS التوقيت, u.name AS المستخدم, a.action AS العملية, a.details AS التفاصيل FROM audit a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 200").fetchall()
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), use_container_width=True, hide_index=True)

# ---------------- 10. تصفير البيانات (مدير فقط) ----------------
elif choice == "⚠️ تصفير البيانات" and is_manager:
    st.header("⚠️ تصفير بيانات النظام")
    st.warning("تنبيه: هذه العملية تمسح البيانات نهائياً ولا يمكن التراجع عنها.")

    delete_products = st.checkbox("مسح المنتجات والعملاء أيضاً (تصفير شامل من الصفر)")
    confirm_text = st.text_input("للتأكيد، اكتب كلمة: تصفير")

    if st.button("🗑️ تنفيذ التصفير الآن", type="primary"):
        if confirm_text.strip() != "تصفير":
            st.error("اكتب كلمة (تصفير) في الخانة أولاً للتأكيد.")
        else:
            try:
                conn.execute("DELETE FROM sale_items")
                conn.execute("DELETE FROM sales")
                conn.execute("DELETE FROM purchases")
                conn.execute("DELETE FROM expenses")
                conn.execute("DELETE FROM stock_moves")
                conn.execute("DELETE FROM stock")
                conn.execute("DELETE FROM audit")
                if delete_products:
                    conn.execute("DELETE FROM products")
                    conn.execute("DELETE FROM customers")
                audit_log_action(conn, me["id"], "تصفير بيانات النظام", "تصفير شامل" if delete_products else "تصفير العمليات فقط")
                conn.commit()
                st.success("✅ تم تصفير جميع البيانات بنجاح!")
                st.rerun()
            except Exception as e:
                conn.rollback()
                st.error(f"حدث خطأ أثناء التصفير: {e}")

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
