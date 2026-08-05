"""
LOST PERSON IDENTIFICATION SYSTEM - COMPLETE VERSION
With Image Matching and All Features
"""
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Email, Length, EqualTo
import csv
import io
import hashlib
import os
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from PIL import Image
import imagehash
import numpy as np
import bcrypt
import requests

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'lost-person-secret-key-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///persons.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'bmp'}

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize database
db = SQLAlchemy(app)

# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'info'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# WTForms for authentication
class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember Me')
    submit = SubmitField('Sign In')

class RegistrationForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=2, max=150)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')

# Person Model
class Person(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(100))
    address = db.Column(db.Text)
    age = db.Column(db.Integer)
    last_seen = db.Column(db.String(200))
    description = db.Column(db.Text)
    image_filename = db.Column(db.String(255))
    image_hash = db.Column(db.String(64))  # SHA256 hash
    perceptual_hash = db.Column(db.String(255))  # For similarity matching
    status = db.Column(db.String(20), default='lost')  # lost, found, reunited
    found_date = db.Column(db.DateTime)
    found_location = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Person {self.name} ({self.phone})>'

# User Model for Authentication
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    def check_password(self, password):
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))
    
    def __repr__(self):
        return f'<User {self.username}>'

# Helper Functions
def allowed_file(filename):
    """Check if file has allowed extension"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def generate_image_hash(image_path):
    """Generate SHA-256 hash for exact matching"""
    with open(image_path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()

def generate_perceptual_hash(image_path):
    """Generate perceptual hash for similarity matching"""
    try:
        image = Image.open(image_path)
        # Convert to RGB if needed
        if image.mode not in ('RGB', 'L'):
            image = image.convert('RGB')
        # Generate perceptual hash
        phash = str(imagehash.phash(image))
        return phash
    except Exception as e:
        print(f"Error generating perceptual hash: {e}")
        return None

def calculate_similarity(hash1, hash2):
    """Calculate similarity percentage between two perceptual hashes"""
    if not hash1 or not hash2:
        return 0
    
    try:
        # Convert string hashes to imagehash objects
        h1 = imagehash.hex_to_hash(hash1)
        h2 = imagehash.hex_to_hash(hash2)
        
        # Calculate hamming distance
        distance = h1 - h2
        
        # Convert distance to percentage similarity
        # Maximum distance for phash is 64
        similarity = max(0, 100 - (distance / 64 * 100))
        return round(similarity, 2)
    except Exception as e:
        print(f"Error calculating similarity: {e}")
        return 0

def init_database():
    """Initialize database tables"""
    with app.app_context():
        db.create_all()
        print("✅ Database initialized successfully!")

# Routes

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            flash('Login successful!', 'success')
            return redirect(next_page) if next_page else redirect(url_for('index'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html', form=form)

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        # Check if username or email already exists
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists', 'error')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered', 'error')
            return redirect(url_for('register'))
        
        # Create new user
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        
        # Make first user admin
        if User.query.count() == 0:
            user.is_admin = True
        
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register_user.html', form=form)

@app.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/')
def index():
    """Home page"""
    total_count = Person.query.count()
    today_count = Person.query.filter(
        db.func.date(Person.created_at) == datetime.today().date()
    ).count()
    
    lost_count = Person.query.filter_by(status='lost').count()
    reunited_count = Person.query.filter_by(status='reunited').count()
    
    stats = {
        'total': total_count,
        'today': today_count,
        'lost': lost_count,
        'reunited': reunited_count
    }
    return render_template('index.html', stats=stats)

@app.route('/register/person', methods=['GET', 'POST'])
@login_required
def register_person():
    """Register a new person"""
    if request.method == 'POST':
        try:
            # Get form data
            name = request.form.get('name', '').strip()
            phone = request.form.get('phone', '').strip()
            email = request.form.get('email', '').strip()
            address = request.form.get('address', '').strip()
            age = request.form.get('age', '')
            last_seen = request.form.get('last_seen', '').strip()
            description = request.form.get('description', '').strip()
            
            # Validate required fields
            if not name or not phone:
                flash('Name and phone number are required!', 'error')
                return redirect(request.url)
            
            # Handle image upload
            if 'image' not in request.files:
                flash('No image file provided!', 'error')
                return redirect(request.url)
            
            image = request.files['image']
            if image.filename == '':
                flash('No image selected!', 'error')
                return redirect(request.url)
            
            if image and allowed_file(image.filename):
                # Generate unique filename
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"{timestamp}_{secure_filename(image.filename)}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                
                # Save image
                image.save(filepath)
                
                # Generate hashes
                img_hash = generate_image_hash(filepath)
                perceptual_hash = generate_perceptual_hash(filepath)
                
                # Check for duplicates by phone
                existing = Person.query.filter_by(phone=phone).first()
                if existing:
                    flash(f'Person with phone {phone} already exists!', 'warning')
                    return redirect(request.url)
                
                # Create new person
                new_person = Person(
                    name=name,
                    phone=phone,
                    email=email,
                    address=address,
                    age=int(age) if age and age.isdigit() else None,
                    last_seen=last_seen,
                    description=description,
                    image_filename=filename,
                    image_hash=img_hash,
                    perceptual_hash=perceptual_hash
                )
                
                db.session.add(new_person)
                db.session.commit()
                
                flash(f'✅ {name} registered successfully!', 'success')
                return redirect(url_for('view_all'))
            else:
                flash('Invalid file type! Allowed: PNG, JPG, JPEG, GIF, BMP', 'error')
                return redirect(request.url)
                
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'error')
            return redirect(request.url)
    
    return render_template('register.html')

@app.route('/search', methods=['GET', 'POST'])
def search():
    """Search persons by text with advanced filters"""
    results = []
    search_type = 'name'
    
    if request.method == 'POST':
        search_query = request.form.get('search_query', '').strip()
        search_by = request.form.get('search_by', 'name')
        status_filter = request.form.get('status_filter', 'all')
        age_min = request.form.get('age_min', '')
        age_max = request.form.get('age_max', '')
        date_from = request.form.get('date_from', '')
        date_to = request.form.get('date_to', '')
        
        # Start with base query
        query = Person.query
        
        # Apply text search
        if search_query:
            if search_by == 'name':
                query = query.filter(Person.name.ilike(f'%{search_query}%'))
            elif search_by == 'phone':
                query = query.filter(Person.phone.ilike(f'%{search_query}%'))
            elif search_by == 'address':
                query = query.filter(Person.address.ilike(f'%{search_query}%'))
            
            search_type = search_by
        
        # Apply status filter
        if status_filter != 'all':
            query = query.filter(Person.status == status_filter)
        
        # Apply age filters
        if age_min and age_min.isdigit():
            query = query.filter(Person.age >= int(age_min))
        if age_max and age_max.isdigit():
            query = query.filter(Person.age <= int(age_max))
        
        # Apply date filters
        if date_from:
            try:
                from_date = datetime.strptime(date_from, '%Y-%m-%d')
                query = query.filter(Person.created_at >= from_date)
            except ValueError:
                pass
        if date_to:
            try:
                to_date = datetime.strptime(date_to, '%Y-%m-%d')
                query = query.filter(Person.created_at <= to_date)
            except ValueError:
                pass
        
        results = query.all()
    
    return render_template('search.html', 
                         results=results, 
                         search_type=search_type)

@app.route('/search/image', methods=['GET', 'POST'])
def search_by_image():
    """Search persons by uploaded image"""
    results = []
    uploaded_image = None
    similarity_threshold = 70  # Minimum similarity percentage
    
    if request.method == 'POST':
        if 'image' not in request.files:
            flash('No image file provided!', 'error')
            return redirect(request.url)
        
        image = request.files['image']
        if image.filename == '':
            flash('No image selected!', 'error')
            return redirect(request.url)
        
        if image and allowed_file(image.filename):
            # Save uploaded image temporarily
            temp_filename = f"search_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
            temp_path = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
            image.save(temp_path)
            uploaded_image = temp_filename
            
            # Generate hashes for search image
            search_hash = generate_image_hash(temp_path)
            search_perceptual = generate_perceptual_hash(temp_path)
            
            # Find exact matches first
            exact_matches = Person.query.filter_by(image_hash=search_hash).all()
            for person in exact_matches:
                person.similarity = 100  # Exact match
            
            # Find similar matches using perceptual hash
            similar_matches = []
            if search_perceptual:
                all_persons = Person.query.filter(Person.perceptual_hash.isnot(None)).all()
                for person in all_persons:
                    if person.id not in [p.id for p in exact_matches]:  # Skip exact matches
                        similarity = calculate_similarity(search_perceptual, person.perceptual_hash)
                        if similarity >= similarity_threshold:
                            person.similarity = similarity
                            similar_matches.append(person)
            
            # Combine results
            results = exact_matches + similar_matches
            
            # Sort by similarity (highest first)
            results.sort(key=lambda x: x.similarity, reverse=True)
            
            # Clean up temp file after a short delay
            import threading
            import time
            
            def delete_temp_file():
                time.sleep(10)  # Wait 10 seconds
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except:
                    pass
            
            threading.Thread(target=delete_temp_file, daemon=True).start()
    
    return render_template('search_image.html', 
                         results=results, 
                         uploaded_image=uploaded_image,
                         threshold=similarity_threshold)

@app.route('/view/all')
def view_all():
    """View all registered persons"""
    persons = Person.query.order_by(Person.created_at.desc()).all()
    return render_template('view_all.html', persons=persons)

@app.route('/person/<int:person_id>')
def view_person(person_id):
    """View single person details"""
    person = Person.query.get_or_404(person_id)
    return render_template('person_detail.html', person=person)

@app.route('/person/<int:person_id>/delete', methods=['POST'])
def delete_person(person_id):
    """Delete a person"""
    person = Person.query.get_or_404(person_id)
    
    # Delete image file
    if person.image_filename:
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], person.image_filename)
        if os.path.exists(image_path):
            os.remove(image_path)
    
    # Delete from database
    db.session.delete(person)
    db.session.commit()
    
    flash(f'✅ {person.name} has been deleted', 'success')
    return redirect(url_for('view_all'))

@app.route('/person/<int:person_id>/status', methods=['POST'])
def update_status(person_id):
    """Update person status"""
    person = Person.query.get_or_404(person_id)
    new_status = request.form.get('status')
    
    if new_status in ['lost', 'found', 'reunited']:
        person.status = new_status
        if new_status == 'found':
            person.found_date = datetime.utcnow()
            person.found_location = request.form.get('found_location', '')
        elif new_status == 'reunited':
            person.found_date = datetime.utcnow()
        
        db.session.commit()
        flash(f'✅ Status updated to {new_status.title()}', 'success')
    else:
        flash('❌ Invalid status', 'error')
    
    return redirect(url_for('view_person', person_id=person_id))

@app.route('/api/search/image', methods=['POST'])
def api_search_image():
    """API endpoint for image search (returns JSON)"""
    if 'image' not in request.files:
        return jsonify({'error': 'No image provided'}), 400
    
    image = request.files['image']
    if image.filename == '':
        return jsonify({'error': 'No image selected'}), 400
    
    try:
        # Save temp file
        temp_filename = f"api_{datetime.now().timestamp()}.jpg"
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
        image.save(temp_path)
        
        # Generate perceptual hash
        search_phash = generate_perceptual_hash(temp_path)
        
        if not search_phash:
            return jsonify({'error': 'Could not process image'}), 400
        
        # Find matches
        matches = []
        all_persons = Person.query.filter(Person.perceptual_hash.isnot(None)).all()
        
        for person in all_persons:
            similarity = calculate_similarity(search_phash, person.perceptual_hash)
            if similarity >= 60:  # 60% threshold for API
                matches.append({
                    'id': person.id,
                    'name': person.name,
                    'phone': person.phone,
                    'image_url': f"/static/uploads/{person.image_filename}",
                    'similarity': similarity,
                    'address': person.address,
                    'last_seen': person.last_seen
                })
        
        # Clean up temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)
        
        return jsonify({
            'success': True,
            'matches': sorted(matches, key=lambda x: x['similarity'], reverse=True),
            'count': len(matches)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/stats')
def stats():
    """Show statistics with detailed analytics"""
    total = Person.query.count()
    today = Person.query.filter(
        db.func.date(Person.created_at) == datetime.today().date()
    ).count()
    
    # Status breakdown
    lost_count = Person.query.filter_by(status='lost').count()
    found_count = Person.query.filter_by(status='found').count()
    reunited_count = Person.query.filter_by(status='reunited').count()
    
    # Age distribution
    age_groups = {
        '0-18': Person.query.filter(Person.age.between(0, 18)).count(),
        '19-35': Person.query.filter(Person.age.between(19, 35)).count(),
        '36-50': Person.query.filter(Person.age.between(36, 50)).count(),
        '51-65': Person.query.filter(Person.age.between(51, 65)).count(),
        '66+': Person.query.filter(Person.age >= 66).count(),
        'Unknown': Person.query.filter(Person.age.is_(None)).count()
    }
    
    # Monthly registrations (last 12 months)
    monthly_data = []
    for i in range(11, -1, -1):
        month_date = datetime.now() - timedelta(days=30*i)
        month_start = month_date.replace(day=1)
        if i == 0:
            month_end = datetime.now()
        else:
            next_month = month_date.replace(day=28) + timedelta(days=4)
            month_end = next_month - timedelta(days=next_month.day)
        
        count = Person.query.filter(
            Person.created_at.between(month_start, month_end)
        ).count()
        monthly_data.append({
            'month': month_start.strftime('%b %Y'),
            'count': count
        })
    
    return render_template('stats.html', 
                         total=total, 
                         today=today,
                         lost_count=lost_count,
                         found_count=found_count,
                         reunited_count=reunited_count,
                         age_groups=age_groups,
                         monthly_data=monthly_data)

@app.route('/cleanup')
def cleanup():
    """Clean up temporary files"""
    try:
        deleted = 0
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            if filename.startswith('temp_') or filename.startswith('search_') or filename.startswith('api_'):
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                if os.path.exists(filepath):
                    os.remove(filepath)
                    deleted += 1
        
        flash(f'✅ Cleaned up {deleted} temporary files', 'success')
    except Exception as e:
        flash(f'Error during cleanup: {str(e)}', 'error')
    
    return redirect(url_for('index'))

@app.route('/export/csv')
@login_required
def export_csv():
    """Export all persons to CSV"""
    try:
        persons = Person.query.all()
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow(['ID', 'Name', 'Phone', 'Email', 'Address', 'Age', 'Last Seen', 
                        'Description', 'Status', 'Found Date', 'Found Location', 'Created At'])
        
        # Write data
        for person in persons:
            writer.writerow([
                person.id,
                person.name,
                person.phone,
                person.email or '',
                person.address or '',
                person.age or '',
                person.last_seen or '',
                person.description or '',
                person.status,
                person.found_date.strftime('%Y-%m-%d %H:%M:%S') if person.found_date else '',
                person.found_location or '',
                person.created_at.strftime('%Y-%m-%d %H:%M:%S')
            ])
        
        output.seek(0)
        
        # Return CSV file
        from flask import Response
        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': 'attachment; filename=persons_export.csv'}
        )
        
    except Exception as e:
        flash(f'Error exporting data: {str(e)}', 'error')
        return redirect(url_for('view_all'))

@app.route('/import/csv', methods=['GET', 'POST'])
@login_required
def import_csv():
    """Import persons from CSV"""
    if request.method == 'POST':
        if 'csv_file' not in request.files:
            flash('No file provided!', 'error')
            return redirect(request.url)
        
        file = request.files['csv_file']
        if file.filename == '':
            flash('No file selected!', 'error')
            return redirect(request.url)
        
        if file and file.filename.endswith('.csv'):
            try:
                # Read CSV content
                stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
                csv_reader = csv.DictReader(stream)
                
                imported = 0
                skipped = 0
                
                for row in csv_reader:
                    try:
                        # Check if person already exists (by phone)
                        existing = Person.query.filter_by(phone=row.get('Phone', '').strip()).first()
                        if existing:
                            skipped += 1
                            continue
                        
                        # Create new person
                        new_person = Person(
                            name=row.get('Name', '').strip(),
                            phone=row.get('Phone', '').strip(),
                            email=row.get('Email', '').strip() or None,
                            address=row.get('Address', '').strip() or None,
                            age=int(row.get('Age', 0)) if row.get('Age', '').strip().isdigit() else None,
                            last_seen=row.get('Last Seen', '').strip() or None,
                            description=row.get('Description', '').strip() or None,
                            status=row.get('Status', 'lost').strip() or 'lost'
                        )
                        
                        # Handle dates
                        if row.get('Found Date', '').strip():
                            try:
                                new_person.found_date = datetime.strptime(row.get('Found Date').strip(), '%Y-%m-%d %H:%M:%S')
                            except:
                                pass
                        
                        new_person.found_location = row.get('Found Location', '').strip() or None
                        
                        db.session.add(new_person)
                        imported += 1
                        
                    except Exception as e:
                        print(f"Error importing row: {e}")
                        skipped += 1
                        continue
                
                db.session.commit()
                flash(f'✅ Imported {imported} persons, skipped {skipped} duplicates', 'success')
                
            except Exception as e:
                db.session.rollback()
                flash(f'Error importing CSV: {str(e)}', 'error')
        
        else:
            flash('Invalid file type! Please upload a CSV file.', 'error')
    
    return render_template('import_csv.html')

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500

# Main entry point
if __name__ == '__main__':
    # Initialize database
    init_database()
    
    print("\n" + "="*60)
    print("🚀 LOST PERSON IDENTIFICATION SYSTEM")
    print("="*60)
    print(f"📁 Database: persons.db")
    print(f"📁 Upload folder: {app.config['UPLOAD_FOLDER']}")
    print(f"🌐 Server: http://127.0.0.1:5000")
    print("="*60)
    print("\nFeatures available:")
    print("✅ Person registration with photo")
    print("✅ Text search (name, phone, address)")
    print("✅ Image-based search with similarity matching")
    print("✅ View all persons")
    print("✅ Statistics dashboard")
    print("="*60 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000)