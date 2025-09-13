import os
from datetime import date, datetime
from flask import (
    Flask, render_template, redirect, url_for,
    flash, request, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, IntegerField, SelectField, DateField, SubmitField, PasswordField
from wtforms.validators import DataRequired, NumberRange, Length, Optional, EqualTo, Email
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

# --- Configuration ---
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "instance", "tasks.db")

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET", "dev-secret-key-change-me")
os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)

app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# Initialize Login Manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- Models ---
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    theme = db.Column(db.String(50), nullable=False, default="default")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Task(db.Model):
    __tablename__ = "tasks"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    priority = db.Column(db.Integer, nullable=False, default=3)
    status = db.Column(db.String(32), nullable=False, default="To Do")
    due_date = db.Column(db.Date, nullable=True)
    icon = db.Column(db.String(10), nullable=True)  # Store emoji/icon
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    def __repr__(self):
        return f"<Task {self.id} {self.title}>"


class JournalEntry(db.Model):
    __tablename__ = "journal_entries"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=True)
    tags = db.Column(db.String(500), nullable=True)  # Comma-separated tags
    icon = db.Column(db.String(10), nullable=True)  # Store emoji/icon
    created_date = db.Column(db.DateTime, nullable=False, default=db.func.current_timestamp())
    updated_date = db.Column(db.DateTime, nullable=False, default=db.func.current_timestamp(), onupdate=db.func.current_timestamp())
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    def __repr__(self):
        return f"<JournalEntry {self.id} {self.title}>"
    
    def get_tags_list(self):
        """Return tags as a list"""
        if self.tags:
            return [tag.strip() for tag in self.tags.split(',') if tag.strip()]
        return []
    
    def set_tags_from_list(self, tags_list):
        """Set tags from a list"""
        self.tags = ','.join(tags_list) if tags_list else None


# --- Forms ---
class LoginForm(FlaskForm):
    username = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')


class RegistrationForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=20)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')


class TaskForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=120)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])
    priority = IntegerField("Priority", validators=[DataRequired(), NumberRange(min=1, max=5)])
    status = SelectField("Status", choices=[("To Do", "To Do"),
                                            ("In Progress", "In Progress"),
                                            ("Completed", "Completed")],
                         validators=[DataRequired()])
    due_date = DateField("Due Date", validators=[Optional()], format="%Y-%m-%d")
    icon = StringField("Icon", validators=[Optional(), Length(max=10)], 
                       render_kw={"placeholder": "Choose an emoji (e.g., 📝, 💼, 🎯)"})
    submit = SubmitField("Save")


class JournalForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=200)])
    content = TextAreaField("Content", validators=[DataRequired(), Length(max=5000)])
    category = StringField("Category", validators=[Optional(), Length(max=50)])
    tags = StringField("Tags", validators=[Optional(), Length(max=500)], 
                       render_kw={"placeholder": "Enter tags separated by commas (e.g., ideas, memories, work)"})
    icon = StringField("Icon", validators=[Optional(), Length(max=10)], 
                       render_kw={"placeholder": "Choose an emoji (e.g., 📖, 💭, ✨)"})
    submit = SubmitField("Save Entry")


class ThemeForm(FlaskForm):
    theme = SelectField("Theme", choices=[
        ("default", "Default"),
        ("dark", "Dark Mode"),
        ("ocean", "Ocean Blue"),
        ("forest", "Forest Green"),
        ("sunset", "Sunset Orange"),
        ("lavender", "Lavender Purple")
    ], validators=[DataRequired()])
    submit = SubmitField("Save Theme")


# --- Helpers ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def create_db():
    """Create DB and tables if not exists."""
    if not os.path.exists(DB_PATH):
        db.create_all()
        app.logger.info("Created new database at %s", DB_PATH)


@app.template_filter("formatdate")
def format_date(value):
    if not value:
        return "-"
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    try:
        return value.strftime("%Y-%m-%d")
    except Exception:
        return str(value)


@app.context_processor
def inject_user_theme():
    """Make current user's theme available to all templates"""
    if current_user.is_authenticated:
        return {'user_theme': current_user.theme}
    return {'user_theme': 'default'}


# --- Routes ---
@app.route("/", endpoint="index")
def root():
    if current_user.is_authenticated:
        return redirect(url_for("tasks"))
    return redirect(url_for("login"))



@app.route("/logout")
@login_required
def logout():
    logout_user()  # clear session
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        email = form.username.data  # Using username field for email
        password = form.password.data
        
        # Find user by email only
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user, remember=False)  # 👈 disables session persistence
            flash('Login successful!', 'success')
            return redirect(url_for('tasks'))
        flash('Invalid email or password', 'danger')
    else:
        # Debug: Print form errors
        if request.method == 'POST':
            print("Login form validation failed!")
            for field, errors in form.errors.items():
                print(f"Field '{field}': {errors}")
    
    return render_template('login.html', form=form)


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        # Check if username already exists
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists. Please choose a different one.', 'danger')
            return render_template('register.html', form=form)
        
        # Check if email already exists
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered. Please use a different email.', 'danger')
            return render_template('register.html', form=form)
        
        # Create new user
        user = User(
            username=form.username.data,
            email=form.email.data
        )
        user.set_password(form.password.data)
        
        db.session.add(user)
        db.session.commit()
        
        # Automatically log in the user after successful registration
        login_user(user, remember=False)
        flash('Registration successful! Welcome to Task Manager!', 'success')
        return redirect(url_for('tasks'))
    else:
        # Debug: Print form errors
        if request.method == 'POST':
            print("Form validation failed!")
            for field, errors in form.errors.items():
                print(f"Field '{field}': {errors}")
    
    return render_template('register.html', form=form)


@app.route("/tasks")
@login_required
def tasks():
    q_status = request.args.get("status", type=str)
    sort = request.args.get("sort", default="priority", type=str)
    tasks_query = Task.query.filter_by(user_id=current_user.id)

    if q_status:
        tasks_query = tasks_query.filter_by(status=q_status)

    if sort == "priority":
        tasks_query = tasks_query.order_by(Task.priority.asc(), Task.due_date.asc().nulls_last())
    elif sort == "due_date":
        tasks_query = tasks_query.order_by(Task.due_date.asc().nulls_last(), Task.priority.asc())
    else:
        tasks_query = tasks_query.order_by(Task.id.desc())

    tasks = tasks_query.all()
    return render_template("index.html", tasks=tasks, selected_status=q_status or "All", sort=sort)


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_task():
    form = TaskForm()
    if form.validate_on_submit():
        task = Task(
            title=form.title.data.strip(),
            description=form.description.data.strip() if form.description.data else None,
            priority=form.priority.data,
            status=form.status.data,
            due_date=form.due_date.data,
            icon=form.icon.data.strip() if form.icon.data else None,
            user_id=current_user.id
        )
        db.session.add(task)
        db.session.commit()
        flash("Task added successfully.", "success")
        return redirect(url_for("tasks"))
    return render_template("form.html", form=form, form_action="Add Task")


@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
@login_required
def edit_task(task_id):
    task = Task.query.get_or_404(task_id)
    if task.user_id != current_user.id:
        abort(403)
    form = TaskForm(obj=task)
    if form.validate_on_submit():
        task.title = form.title.data.strip()
        task.description = form.description.data.strip() if form.description.data else None
        task.priority = form.priority.data
        task.status = form.status.data
        task.due_date = form.due_date.data
        task.icon = form.icon.data.strip() if form.icon.data else None
        db.session.commit()
        flash("Task updated successfully.", "success")
        return redirect(url_for("tasks"))
    return render_template("form.html", form=form, form_action="Edit Task", task=task)


@app.route("/delete/<int:task_id>", methods=["GET", "POST"])
@login_required
def delete_task(task_id):
    task = Task.query.get_or_404(task_id)
    if task.user_id != current_user.id:
        abort(403)
    if request.method == "POST":
        db.session.delete(task)
        db.session.commit()
        flash("Task deleted.", "info")
        return redirect(url_for("tasks"))
    return render_template("delete.html", task=task)


# --- Journal Routes ---
@app.route("/journal")
@login_required
def journal():
    """View all journal entries with filtering options"""
    # Get filter parameters
    category_filter = request.args.get("category", type=str)
    tag_filter = request.args.get("tag", type=str)
    date_filter = request.args.get("date", type=str)
    sort_by = request.args.get("sort", default="newest", type=str)
    
    # Build query
    query = JournalEntry.query.filter_by(user_id=current_user.id)
    
    # Apply filters
    if category_filter:
        query = query.filter(JournalEntry.category == category_filter)
    
    if tag_filter:
        query = query.filter(JournalEntry.tags.contains(tag_filter))
    
    if date_filter:
        try:
            filter_date = datetime.strptime(date_filter, "%Y-%m-%d").date()
            query = query.filter(db.func.date(JournalEntry.created_date) == filter_date)
        except ValueError:
            pass
    
    # Apply sorting
    if sort_by == "oldest":
        query = query.order_by(JournalEntry.created_date.asc())
    elif sort_by == "title":
        query = query.order_by(JournalEntry.title.asc())
    elif sort_by == "category":
        query = query.order_by(JournalEntry.category.asc().nulls_last(), JournalEntry.created_date.desc())
    else:  # newest
        query = query.order_by(JournalEntry.created_date.desc())
    
    entries = query.all()
    
    # Get unique categories and tags for filter dropdowns
    categories = db.session.query(JournalEntry.category).filter_by(user_id=current_user.id).distinct().all()
    categories = [cat[0] for cat in categories if cat[0]]
    
    # Get all tags
    all_tags = []
    for entry in JournalEntry.query.filter_by(user_id=current_user.id).all():
        all_tags.extend(entry.get_tags_list())
    unique_tags = list(set(all_tags))
    
    # Get total count
    total_entries = JournalEntry.query.filter_by(user_id=current_user.id).count()
    
    return render_template("journal.html", 
                         entries=entries, 
                         categories=categories,
                         unique_tags=unique_tags,
                         total_entries=total_entries,
                         current_category=category_filter,
                         current_tag=tag_filter,
                         current_date=date_filter,
                         current_sort=sort_by)


@app.route("/journal/add", methods=["GET", "POST"])
@login_required
def add_journal_entry():
    """Add a new journal entry"""
    form = JournalForm()
    if form.validate_on_submit():
        entry = JournalEntry(
            title=form.title.data.strip(),
            content=form.content.data.strip(),
            category=form.category.data.strip() if form.category.data else None,
            icon=form.icon.data.strip() if form.icon.data else None,
            user_id=current_user.id
        )
        
        # Process tags
        if form.tags.data:
            tags_list = [tag.strip() for tag in form.tags.data.split(',') if tag.strip()]
            entry.set_tags_from_list(tags_list)
        
        db.session.add(entry)
        db.session.commit()
        flash("Journal entry added successfully!", "success")
        return redirect(url_for("journal"))
    
    return render_template("journal_form.html", form=form, form_action="Add Journal Entry")


@app.route("/journal/edit/<int:entry_id>", methods=["GET", "POST"])
@login_required
def edit_journal_entry(entry_id):
    """Edit an existing journal entry"""
    entry = JournalEntry.query.get_or_404(entry_id)
    if entry.user_id != current_user.id:
        abort(403)
    
    form = JournalForm(obj=entry)
    if form.validate_on_submit():
        entry.title = form.title.data.strip()
        entry.content = form.content.data.strip()
        entry.category = form.category.data.strip() if form.category.data else None
        entry.icon = form.icon.data.strip() if form.icon.data else None
        
        # Process tags
        if form.tags.data:
            tags_list = [tag.strip() for tag in form.tags.data.split(',') if tag.strip()]
            entry.set_tags_from_list(tags_list)
        else:
            entry.tags = None
        
        db.session.commit()
        flash("Journal entry updated successfully!", "success")
        return redirect(url_for("journal"))
    
    # Pre-populate tags field
    if entry.tags:
        form.tags.data = ', '.join(entry.get_tags_list())
    
    return render_template("journal_form.html", form=form, form_action="Edit Journal Entry", entry=entry)


@app.route("/journal/delete/<int:entry_id>", methods=["GET", "POST"])
@login_required
def delete_journal_entry(entry_id):
    """Delete a journal entry"""
    entry = JournalEntry.query.get_or_404(entry_id)
    if entry.user_id != current_user.id:
        abort(403)
    
    if request.method == "POST":
        db.session.delete(entry)
        db.session.commit()
        flash("Journal entry deleted.", "info")
        return redirect(url_for("journal"))
    
    return render_template("journal_delete.html", entry=entry)


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """User settings page with theme selection"""
    form = ThemeForm()
    if form.validate_on_submit():
        current_user.theme = form.theme.data
        db.session.commit()
        flash("Theme updated successfully!", "success")
        return redirect(url_for("settings"))
    
    # Pre-populate form with current theme
    form.theme.data = current_user.theme
    
    return render_template("settings.html", form=form)


# --- Error Handlers ---
@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html"), 403


@app.errorhandler(500)
def server_error(e):
    app.logger.error("Server error: %s", e)
    return render_template("500.html"), 500


# --- CLI Commands ---
@app.cli.command("create-user")
def create_user():
    """Create a new user."""
    username = input("Enter username: ")
    password = input("Enter password: ")

    user = User(username=username)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    print(f"Created user: {username}")


@app.cli.command("seed")
def seed():
    """Seed the database with example tasks."""
    create_db()
    if Task.query.count() == 0:
        # Create a test user if none exists
        user = User.query.first()
        if not user:
            user = User(username="admin")
            user.set_password("admin")
            db.session.add(user)
            db.session.commit()

        t1 = Task(title="Finish report", description="Complete monthly report", priority=1,
                  status="In Progress", due_date=date.today(), user_id=user.id)
        t2 = Task(title="Plan meeting", description="Agenda for team meeting", priority=3,
                  status="To Do", due_date=date.today(), user_id=user.id)
        t3 = Task(title="Backup files", description="Backup to cloud", priority=4,
                  status="To Do", due_date=None, user_id=user.id)
        db.session.add_all([t1, t2, t3])
        db.session.commit()
        print("Seeded database with example tasks.")
    else:
        print("Database already seeded.")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
