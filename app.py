import os
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from database import db, User, Item, BorrowRequest

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-this-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "borrowbuddy.db")
)
if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgres://"):
    app.config["SQLALCHEMY_DATABASE_URI"] = app.config["SQLALCHEMY_DATABASE_URI"].replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

with app.app_context():
    db.create_all()

@app.context_processor
def inject_counts():
    if current_user.is_authenticated:
        pending_count = BorrowRequest.query.join(Item).filter(
            Item.owner_id == current_user.id, BorrowRequest.status == "Pending"
        ).count()
        return {"pending_count": pending_count}
    return {"pending_count": 0}

@app.route("/")
def home():
    items = Item.query.filter_by(available=True).order_by(Item.created_at.desc()).limit(6).all()
    return render_template("index.html", items=items)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        community = request.form.get("community", "").strip() or "MIT AOE Community"
        if not name or not email or not password:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("register"))
        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))
        if User.query.filter_by(email=email).first():
            flash("This email is already registered. Please log in.", "error")
            return redirect(url_for("login"))
        user = User(name=name, email=email, password=generate_password_hash(password), community=community)
        db.session.add(user)
        db.session.commit()
        flash("Account created successfully. You can now log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Welcome back to BorrowBuddy!", "success")
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have logged out.", "success")
    return redirect(url_for("home"))

@app.route("/explore")
def explore():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    query = Item.query.filter_by(available=True)
    if search:
        term = f"%{search}%"
        query = query.filter(db.or_(Item.name.ilike(term), Item.description.ilike(term), Item.category.ilike(term)))
    if category:
        query = query.filter_by(category=category)
    items = query.order_by(Item.created_at.desc()).all()
    categories = ["Books", "Electronics", "Sports", "Tools", "Accessories", "Other"]
    return render_template("explore.html", items=items, search=search, category=category, categories=categories)

@app.route("/item/<int:item_id>")
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    return render_template("item_detail.html", item=item, today=date.today().isoformat())

@app.route("/add-item", methods=["GET", "POST"])
@login_required
def add_item():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "Other")
        price_text = request.form.get("price_per_day", "0")
        if not name or not description:
            flash("Please enter the item name and description.", "error")
            return redirect(url_for("add_item"))
        try:
            price = float(price_text)
            if price < 0:
                raise ValueError
        except ValueError:
            flash("Enter a valid daily rental price.", "error")
            return redirect(url_for("add_item"))
        image_name = ""
        photo = request.files.get("image")
        if photo and photo.filename:
            if not allowed_file(photo.filename):
                flash("Upload a JPG, PNG or WEBP image.", "error")
                return redirect(url_for("add_item"))
            image_name = secure_filename(photo.filename)
            stem, ext = os.path.splitext(image_name)
            image_name = f"{stem}_{current_user.id}_{int(date.today().strftime('%Y%m%d'))}{ext.lower()}"
            photo.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))
        item = Item(name=name, description=description, category=category, price_per_day=price,
                    image=image_name, owner_id=current_user.id)
        db.session.add(item)
        db.session.commit()
        flash("Your item is now listed on BorrowBuddy!", "success")
        return redirect(url_for("dashboard"))
    return render_template("add_item.html")

@app.route("/request/<int:item_id>", methods=["POST"])
@login_required
def create_request(item_id):
    item = Item.query.get_or_404(item_id)
    if item.owner_id == current_user.id:
        flash("You cannot request your own item.", "error")
        return redirect(url_for("item_detail", item_id=item.id))
    if not item.available:
        flash("This item is currently unavailable.", "error")
        return redirect(url_for("item_detail", item_id=item.id))
    try:
        start_date = date.fromisoformat(request.form.get("start_date", ""))
        return_date = date.fromisoformat(request.form.get("return_date", ""))
    except ValueError:
        flash("Please select valid borrowing dates.", "error")
        return redirect(url_for("item_detail", item_id=item.id))
    if start_date < date.today() or return_date <= start_date:
        flash("Choose a future start date and a return date after it.", "error")
        return redirect(url_for("item_detail", item_id=item.id))
    existing = BorrowRequest.query.filter_by(item_id=item.id, borrower_id=current_user.id, status="Pending").first()
    if existing:
        flash("You already have a pending request for this item.", "error")
        return redirect(url_for("item_detail", item_id=item.id))
    days = (return_date - start_date).days
    borrow = BorrowRequest(item_id=item.id, borrower_id=current_user.id, start_date=start_date,
                           return_date=return_date, total_price=days * item.price_per_day)
    db.session.add(borrow)
    db.session.commit()
    flash("Borrow request sent to the owner.", "success")
    return redirect(url_for("dashboard"))

@app.route("/requests")
@login_required
def requests_page():
    incoming = BorrowRequest.query.join(Item).filter(Item.owner_id == current_user.id).order_by(BorrowRequest.created_at.desc()).all()
    outgoing = BorrowRequest.query.filter_by(borrower_id=current_user.id).order_by(BorrowRequest.created_at.desc()).all()
    return render_template("requests.html", incoming=incoming, outgoing=outgoing)

@app.route("/request/<int:request_id>/<action>", methods=["POST"])
@login_required
def update_request(request_id, action):
    borrow = BorrowRequest.query.get_or_404(request_id)
    if borrow.item.owner_id != current_user.id:
        flash("You are not allowed to update this request.", "error")
        return redirect(url_for("requests_page"))
    if action in {"accept", "reject"} and borrow.status != "Pending":
        flash("This request has already been processed.", "error")
        return redirect(url_for("requests_page"))
    if action == "returned" and borrow.status != "Accepted":
        flash("Only accepted requests can be marked returned.", "error")
        return redirect(url_for("requests_page"))
    if action == "accept":
        if not borrow.item.available:
            flash("This item is already unavailable.", "error")
        else:
            borrow.status = "Accepted"
            borrow.item.available = False
            db.session.commit()
            flash("Request accepted. Coordinate the handover with the borrower.", "success")
    elif action == "reject":
        borrow.status = "Rejected"
        db.session.commit()
        flash("Request rejected.", "success")
    elif action == "returned":
        if borrow.status != "Accepted":
            flash("Only accepted requests can be marked returned.", "error")
        else:
            borrow.status = "Returned"
            borrow.item.available = True
            db.session.commit()
            flash("Item marked as returned and listed as available again.", "success")
    return redirect(url_for("requests_page"))

@app.route("/dashboard")
@login_required
def dashboard():
    my_items = Item.query.filter_by(owner_id=current_user.id).order_by(Item.created_at.desc()).all()
    my_requests = BorrowRequest.query.filter_by(borrower_id=current_user.id).order_by(BorrowRequest.created_at.desc()).all()
    incoming_count = BorrowRequest.query.join(Item).filter(Item.owner_id == current_user.id, BorrowRequest.status == "Pending").count()
    return render_template("dashboard.html", my_items=my_items, my_requests=my_requests, incoming_count=incoming_count)

@app.route("/item/<int:item_id>/availability", methods=["POST"])
@login_required
def toggle_availability(item_id):
    item = Item.query.get_or_404(item_id)
    if item.owner_id != current_user.id:
        flash("You can only update your own listings.", "error")
    elif any(r.status == "Accepted" for r in item.requests):
        flash("This item has an active accepted request. Mark it returned first.", "error")
    else:
        item.available = not item.available
        db.session.commit()
        flash("Item availability updated.", "success")
    return redirect(url_for("dashboard"))

@app.route("/about")
def about():
    return render_template("about.html")

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1")
