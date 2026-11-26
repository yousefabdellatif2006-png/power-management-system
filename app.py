import os, sqlite3, secrets
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, g, request, redirect, url_for, render_template, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

APP_DIR=os.path.dirname(os.path.abspath(__file__))
DB_PATH=os.path.join(APP_DIR,"power.db")
DATABASE_URL=os.environ.get("DATABASE_URL","").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL="postgresql://"+DATABASE_URL[len("postgres://"):]
USE_POSTGRES=DATABASE_URL.startswith("postgresql://")
app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY","local-development-only-change-before-deployment")
app.config["SESSION_COOKIE_HTTPONLY"]=True
app.config["SESSION_COOKIE_SAMESITE"]="Lax"
app.config["SESSION_COOKIE_SECURE"]=os.environ.get("COOKIE_SECURE","1" if os.environ.get("RENDER") else "0")=="1"
app.config["PERMANENT_SESSION_LIFETIME"]=timedelta(hours=12)

USERS=[
 ("admin","Admin","manager"),
 ("yousef","Yousef","employee"),
 ("anton","Anton","employee"),
 ("boly","Boly","employee"),
 ("fady","Fady","employee"),
]

class DBConnection:
    def __init__(self, conn, postgres=False):
        self.conn=conn
        self.postgres=postgres
    def execute(self, sql, params=()):
        if self.postgres:
            sql=sql.replace("?", "%s")
        return self.conn.execute(sql, params)
    def executescript(self, sql):
        if self.postgres:
            for statement in sql.split(";"):
                if statement.strip(): self.conn.execute(statement)
        else:
            self.conn.executescript(sql)
    def commit(self): return self.conn.commit()
    def rollback(self): return self.conn.rollback()
    def close(self): return self.conn.close()

def connect_db():
    if USE_POSTGRES:
        if psycopg is None:
            raise RuntimeError("ثبت مكتبة psycopg[binary] لتشغيل PostgreSQL")
        return DBConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row), True)
    conn=sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return DBConnection(conn, False)

def db():
    if "db" not in g:
        g.db=connect_db()
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    conn=g.pop("db",None)
    if conn: conn.close()

def init_db():
    conn=connect_db()
    schema="""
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
    if USE_POSTGRES:
        schema=schema.replace("id INTEGER PRIMARY KEY", "id BIGSERIAL PRIMARY KEY")
        schema=schema.replace("INTEGER NOT NULL REFERENCES", "BIGINT NOT NULL REFERENCES")
        schema=schema.replace("INTEGER REFERENCES", "BIGINT REFERENCES")
    conn.executescript(schema)
    for username,name,role in USERS:
        row=conn.execute("SELECT id FROM users WHERE username=?",(username,)).fetchone()
        if not row:
            conn.execute("INSERT INTO users(username,name,role,password_hash) VALUES(?,?,?,?)",
                         (username,name,role,generate_password_hash("Power@123")))
        else:
            conn.execute("UPDATE users SET name=?, role=? WHERE username=?",(name,role,username))
    conn.commit()
    conn.close()

def current_user():
    if "user_id" not in session: return None
    return db().execute("SELECT * FROM users WHERE id=? AND active=1",(session["user_id"],)).fetchone()

@app.before_request
def protect_posts():
    if "csrf_token" not in session:
        session["csrf_token"]=secrets.token_urlsafe(32)
    if request.method=="POST":
        sent=request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            abort(400)

@app.context_processor
def inject_user():
    return {"me":current_user(),"money":lambda n: f"{float(n or 0):,.2f} ج.م", "csrf_token":session.get("csrf_token", "")}

def login_required(fn):
    @wraps(fn)
    def wrapper(*args,**kwargs):
        if not current_user(): return redirect(url_for("login"))
        return fn(*args,**kwargs)
    return wrapper

def manager_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args,**kwargs):
        if current_user()["role"]!="manager":
            flash("هذه العملية متاحة للمدير فقط.","danger"); return redirect(url_for("dashboard"))
        return fn(*args,**kwargs)
    return wrapper

def audit(action,details=""):
    db().execute("INSERT INTO audit(user_id,action,details,created_at) VALUES(?,?,?,?)",
                 (current_user()["id"],action,details,datetime.now().isoformat(timespec="seconds")))
    db().commit()

@app.route("/")
def home(): return redirect(url_for("dashboard") if current_user() else url_for("login"))

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        u=db().execute("SELECT * FROM users WHERE username=? AND active=1",(request.form.get("username","").strip().lower(),)).fetchone()
        if u and check_password_hash(u["password_hash"],request.form.get("password","")):
            session.clear(); session["user_id"]=u["id"]; session.permanent=True
            audit("تسجيل دخول",u["name"])
            return redirect(url_for("dashboard"))
        flash("اسم المستخدم أو كلمة المرور غير صحيحة.","danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    session.clear(); return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    conn=db()
    sales=conn.execute("SELECT COALESCE(SUM(total),0) total,COALESCE(SUM(paid),0) paid,COUNT(*) count FROM sales").fetchone()
    costs=conn.execute("SELECT COALESCE(SUM(si.quantity*si.unit_cost),0) cost FROM sale_items si JOIN sales s ON s.id=si.sale_id").fetchone()["cost"]
    expenses=conn.execute("SELECT COALESCE(SUM(amount),0) n FROM expenses").fetchone()["n"]
    stock_value=conn.execute("SELECT COALESCE(SUM(st.quantity*p.cost),0) n FROM stock st JOIN products p ON p.id=st.product_id").fetchone()["n"]
    purchases_total=conn.execute("SELECT COALESCE(SUM(total),0) n FROM purchases").fetchone()["n"]
    purchases_count=conn.execute("SELECT COUNT(*) n FROM purchases").fetchone()["n"]
    by_user=conn.execute("""SELECT u.name,COALESCE(SUM(s.total),0) total,COUNT(s.id) count
      FROM users u LEFT JOIN sales s ON s.user_id=u.id GROUP BY u.id ORDER BY total DESC""").fetchall()
    recent=conn.execute("""SELECT s.*,u.name seller FROM sales s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC LIMIT 8""").fetchall()
    low=conn.execute("""SELECT p.name,u.name employee,st.quantity FROM stock st JOIN products p ON p.id=st.product_id JOIN users u ON u.id=st.user_id WHERE st.quantity<=3 ORDER BY st.quantity""").fetchall()
    return render_template("dashboard.html",sales=sales,costs=costs,expenses=expenses,profit=float(sales["total"])-costs-expenses,
        stock_value=stock_value,purchases_total=purchases_total,purchases_count=purchases_count,by_user=by_user,recent=recent,low=low)

@app.route("/products",methods=["GET","POST"])
@login_required
def products():
    conn=db()
    if request.method=="POST":
        if current_user()["role"]!="manager": abort(403)
        try:
            conn.execute("INSERT INTO products(sku,name,category,cost,price,created_at) VALUES(?,?,?,?,?,?)",
                (request.form.get("sku") or None,request.form["name"].strip(),request.form.get("category","إكسسوارات"),
                 float(request.form["cost"]),float(request.form["price"]),datetime.now().isoformat(timespec="seconds")))
            conn.commit(); audit("إضافة منتج",request.form["name"]); flash("تمت إضافة المنتج.","success")
        except Exception:
            conn.rollback(); flash("تعذر إضافة المنتج؛ راجع البيانات وتأكد أن كود المنتج غير مستخدم.","danger")
        return redirect(url_for("products"))
    items=conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    return render_template("products.html",products=items)

@app.route("/stock",methods=["GET","POST"])
@login_required
def stock():
    conn=db(); is_manager=current_user()["role"]=="manager"
    if request.method=="POST":
        if not is_manager: abort(403)
        try:
            uid=int(request.form["user_id"]); pid=int(request.form["product_id"]); qty=int(request.form["quantity"])
            if qty<=0: raise ValueError()
            employee=conn.execute("SELECT id FROM users WHERE id=? AND role='employee' AND active=1",(uid,)).fetchone()
            if not employee: raise ValueError()
            manager_id=current_user()["id"]
            source=conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?"+(" FOR UPDATE" if USE_POSTGRES else ""),(manager_id,pid)).fetchone()
            if not source or source["quantity"]<qty:
                flash("الكمية غير كافية في مخزون Admin. سجّل المشتريات أولًا أو راجع المخزون.","danger")
                return redirect(url_for("stock"))
            conn.execute("UPDATE stock SET quantity=quantity-? WHERE user_id=? AND product_id=?",(qty,manager_id,pid))
            row=conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?",(uid,pid)).fetchone()
            if row: conn.execute("UPDATE stock SET quantity=quantity+? WHERE user_id=? AND product_id=?",(qty,uid,pid))
            else: conn.execute("INSERT INTO stock(user_id,product_id,quantity) VALUES(?,?,?)",(uid,pid,qty))
            now=datetime.now().isoformat(timespec="seconds")
            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                (manager_id,pid,"صرف عهدة لموظف",qty,request.form.get("note",""),manager_id,now))
            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                (uid,pid,"استلام عهدة",qty,request.form.get("note",""),manager_id,now))
            conn.commit(); audit("تسليم عهدة",f"user={uid}, product={pid}, qty={qty}"); flash("تم تسجيل العهدة.","success")
        except Exception:
            conn.rollback(); flash("تعذر تسجيل العهدة. راجع البيانات.","danger")
        return redirect(url_for("stock"))
    q="""SELECT st.*,p.name product,p.sku,u.name employee FROM stock st JOIN products p ON p.id=st.product_id JOIN users u ON u.id=st.user_id"""
    rows=conn.execute(q+" ORDER BY u.name,p.name").fetchall()
    users=conn.execute("SELECT id,name FROM users WHERE role='employee' AND active=1 ORDER BY name").fetchall()
    products=conn.execute("SELECT id,name FROM products ORDER BY name").fetchall()
    return render_template("stock.html",rows=rows,users=users,products=products,is_manager=is_manager)

@app.route("/sales",methods=["GET","POST"])
@login_required
def sales():
    conn=db()
    if request.method=="POST":
        try:
            pid=int(request.form["product_id"]); qty=int(request.form["quantity"]); price=float(request.form["unit_price"]); paid=float(request.form["paid"])
            if qty<=0 or price<0 or paid<0: raise ValueError()
            uid=current_user()["id"]
            st=conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?"+(" FOR UPDATE" if USE_POSTGRES else ""),(uid,pid)).fetchone()
            if not st or st["quantity"]<qty:
                flash("الكمية غير متاحة في عهدتك. راجع المخزون مع المدير.","danger"); return redirect(url_for("sales"))
            p=conn.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone()
            total=qty*price
            if paid>total: raise ValueError()
            cname=request.form.get("customer_name","").strip()
            customer_id=None
            if cname:
                c=conn.execute("SELECT id FROM customers WHERE name=? AND COALESCE(phone,'')=COALESCE(?, '')",(cname,request.form.get("phone"))).fetchone()
                if c: customer_id=c["id"]
                else:
                    customer_id=conn.execute("INSERT INTO customers(name,phone) VALUES(?,?) RETURNING id",(cname,request.form.get("phone"))).fetchone()["id"]
            invoice="PWR-"+datetime.now().strftime("%y%m%d%H%M%S%f")[:17]
            sid=conn.execute("INSERT INTO sales(invoice_no,user_id,customer_id,customer_name,total,paid,payment_method,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id",
                (invoice,uid,customer_id,cname,total,paid,request.form.get("payment_method","كاش"),request.form.get("notes",""),datetime.now().isoformat(timespec="seconds"))).fetchone()["id"]
            conn.execute("INSERT INTO sale_items(sale_id,product_id,quantity,unit_price,unit_cost) VALUES(?,?,?,?,?)",(sid,pid,qty,price,p["cost"]))
            conn.execute("UPDATE stock SET quantity=quantity-? WHERE user_id=? AND product_id=?",(qty,uid,pid))
            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                (uid,pid,"بيع",qty,invoice,uid,datetime.now().isoformat(timespec="seconds")))
            conn.commit(); audit("تسجيل بيع",f"{invoice} - {p['name']} x{qty}"); flash(f"تم تسجيل الفاتورة {invoice}.","success")
        except Exception:
            conn.rollback(); flash("تعذر تسجيل البيع. راجع الكمية والسعر والمبلغ المدفوع وتأكد من توفر المخزون.","danger")
        return redirect(url_for("sales"))
    rows=conn.execute("""SELECT s.*,u.name seller FROM sales s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC""").fetchall()
    inventory=conn.execute("""SELECT st.product_id,st.quantity,p.name,p.price FROM stock st JOIN products p ON p.id=st.product_id WHERE st.user_id=? AND st.quantity>0 ORDER BY p.name""",(current_user()["id"],)).fetchall()
    return render_template("sales.html",sales=rows,inventory=inventory)

@app.route("/purchases",methods=["GET","POST"])
@manager_required
def purchases():
    conn=db()
    if request.method=="POST":
        try:
            pid=int(request.form["product_id"])
            qty=int(request.form["quantity"])
            unit_cost=float(request.form["unit_cost"])
            if qty<=0 or unit_cost<0: raise ValueError()
            product=conn.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone()
            if not product: raise ValueError()
            supplier=request.form.get("supplier","").strip()
            if not supplier: raise ValueError()
            total=qty*unit_cost
            manager_id=current_user()["id"]
            row=conn.execute("SELECT quantity FROM stock WHERE user_id=? AND product_id=?",(manager_id,pid)).fetchone()
            if row:
                conn.execute("UPDATE stock SET quantity=quantity+? WHERE user_id=? AND product_id=?",(qty,manager_id,pid))
            else:
                conn.execute("INSERT INTO stock(user_id,product_id,quantity) VALUES(?,?,?)",(manager_id,pid,qty))
            # Weighted-average product cost keeps future COGS estimates more representative.
            current_qty=int(row["quantity"]) if row else 0
            old_cost=float(product["cost"])
            new_cost=((current_qty*old_cost)+(qty*unit_cost))/(current_qty+qty) if current_qty+qty else unit_cost
            conn.execute("UPDATE products SET cost=? WHERE id=?",(new_cost,pid))
            now=datetime.now().isoformat(timespec="seconds")
            conn.execute("INSERT INTO purchases(supplier,product_id,quantity,unit_cost,total,created_by,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (supplier,pid,qty,unit_cost,total,manager_id,request.form.get("notes",""),now))
            conn.execute("INSERT INTO stock_moves(user_id,product_id,move_type,quantity,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                (manager_id,pid,"شراء بضاعة",qty,f"المورد: {supplier}",manager_id,now))
            conn.commit()
            audit("تسجيل مشتريات",f"{supplier} - {product['name']} x{qty} - {total:.2f} EGP")
            flash("تم تسجيل الشراء وإضافة الكمية إلى مخزون Admin.","success")
        except Exception:
            conn.rollback(); flash("تعذر تسجيل الشراء. راجع المورد والمنتج والكمية وسعر الشراء.","danger")
        return redirect(url_for("purchases"))
    rows=conn.execute("""SELECT pu.*,p.name product,u.name buyer FROM purchases pu
        JOIN products p ON p.id=pu.product_id JOIN users u ON u.id=pu.created_by ORDER BY pu.id DESC""").fetchall()
    products=conn.execute("SELECT id,name,cost FROM products ORDER BY name").fetchall()
    return render_template("purchases.html",purchases=rows,products=products)

@app.route("/expenses",methods=["GET","POST"])
@login_required
def expenses():
    conn=db()
    if request.method=="POST":
        try:
            amount=float(request.form["amount"])
            if amount<=0: raise ValueError()
            conn.execute("INSERT INTO expenses(user_id,title,amount,category,notes,created_at) VALUES(?,?,?,?,?,?)",
                (current_user()["id"],request.form["title"].strip(),amount,request.form.get("category","عام"),request.form.get("notes",""),datetime.now().isoformat(timespec="seconds")))
            conn.commit(); audit("إضافة مصروف",request.form["title"]); flash("تم تسجيل المصروف.","success")
        except Exception: flash("راجع بيانات المصروف.","danger")
        return redirect(url_for("expenses"))
    rows=conn.execute("SELECT e.*,u.name employee FROM expenses e JOIN users u ON u.id=e.user_id ORDER BY e.id DESC").fetchall()
    return render_template("expenses.html",expenses=rows)

@app.route("/team")
@manager_required
def team():
    rows=db().execute("SELECT id,name,username,role,active FROM users ORDER BY CASE WHEN role='manager' THEN 0 ELSE 1 END, name").fetchall()
    return render_template("team.html",users=rows)

@app.route("/team/add",methods=["POST"])
@manager_required
def add_team_member():
    username=request.form.get("username","").strip().lower()
    name=request.form.get("name","").strip()
    password=request.form.get("password","")
    if not username or not username.replace("_", "").isalnum() or not name or len(password)<8:
        flash("اكتب اسمًا واسم دخول صالحًا وكلمة مرور لا تقل عن 8 أحرف.","danger")
        return redirect(url_for("team"))
    try:
        db().execute("INSERT INTO users(username,name,role,password_hash,active) VALUES(?,?,?,?,1)",
                     (username,name,"employee",generate_password_hash(password)))
        db().commit(); audit("إضافة موظف",f"{name} ({username})")
        flash("تم إنشاء حساب الموظف.","success")
    except Exception:
        db().rollback(); flash("اسم الدخول مستخدم بالفعل أو البيانات غير صحيحة.","danger")
    return redirect(url_for("team"))

@app.route("/team/reset/<int:user_id>",methods=["POST"])
@manager_required
def reset_team_password(user_id):
    password=request.form.get("new_password","")
    if len(password)<8:
        flash("كلمة المرور يجب ألا تقل عن 8 أحرف.","danger")
    else:
        target=db().execute("SELECT id,username FROM users WHERE id=? AND role='employee'",(user_id,)).fetchone()
        if target:
            db().execute("UPDATE users SET password_hash=? WHERE id=?",(generate_password_hash(password),user_id)); db().commit()
            audit("إعادة تعيين كلمة مرور موظف",target["username"]); flash("تم تحديث كلمة المرور.","success")
        else:
            flash("لا يمكن تغيير بيانات هذا الحساب.","danger")
    return redirect(url_for("team"))

@app.route("/team/toggle/<int:user_id>",methods=["POST"])
@manager_required
def toggle_team_member(user_id):
    target=db().execute("SELECT id,username,active FROM users WHERE id=? AND role='employee'",(user_id,)).fetchone()
    if not target:
        flash("الحساب غير موجود أو لا يمكن إيقافه.","danger")
    else:
        db().execute("UPDATE users SET active=? WHERE id=?",(0 if target["active"] else 1,user_id)); db().commit()
        audit("تغيير حالة موظف",target["username"]); flash("تم تحديث حالة الحساب.","success")
    return redirect(url_for("team"))

@app.route("/team/password",methods=["POST"])
@login_required
def change_password():
    old=request.form.get("old_password",""); new=request.form.get("new_password","")
    u=current_user()
    if not check_password_hash(u["password_hash"],old) or len(new)<8:
        flash("كلمة المرور الحالية غير صحيحة أو الجديدة أقل من 8 أحرف.","danger")
    else:
        db().execute("UPDATE users SET password_hash=? WHERE id=?",(generate_password_hash(new),u["id"])); db().commit()
        flash("تم تغيير كلمة المرور.","success"); audit("تغيير كلمة المرور")
    return redirect(url_for("dashboard"))

@app.route("/reports")
@login_required
def reports():
    conn=db()
    rows=conn.execute("""SELECT p.name, SUM(si.quantity) qty, SUM(si.quantity*si.unit_price) revenue,
      SUM(si.quantity*si.unit_cost) cost FROM sale_items si JOIN products p ON p.id=si.product_id GROUP BY p.id ORDER BY revenue DESC""").fetchall()
    return render_template("reports.html",rows=rows)

@app.route("/audit")
@manager_required
def audit_log():
    rows=db().execute("SELECT a.*,u.name FROM audit a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 200").fetchall()
    return render_template("audit.html",rows=rows)

@app.errorhandler(403)
def forbidden(e): return render_template("base.html",content_message="ليس لديك صلاحية لتنفيذ هذا الإجراء."),403

@app.route("/health")
def health():
    try:
        db().execute("SELECT 1").fetchone()
        return {"status":"ok"}, 200
    except Exception:
        return {"status":"error"}, 500

init_db()
if __name__=="__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG")=="1",host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
