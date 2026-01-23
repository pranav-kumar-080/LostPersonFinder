"""
LOST PERSON IDENTIFICATION SYSTEM - COMPLETE VERSION
With Image Matching and All Features
"""
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
import hashlib
import os
from werkzeug.utils import secure_filename
from datetime import datetime
from PIL import Image
import imagehash
import numpy as np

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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Person {self.name} ({self.phone})>'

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
@app.route('/')
def index():
    """Home page"""
    total_count = Person.query.count()
    today_count = Person.query.filter(
        db.func.date(Person.created_at) == datetime.today().date()
    ).count()
    
    stats = {
        'total': total_count,
        'today': today_count
    }
    return render_template('index.html', stats=stats)

@app.route('/register', methods=['GET', 'POST'])
def register():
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
    """Search persons by text"""
    results = []
    search_type = 'name'
    
    if request.method == 'POST':
        search_query = request.form.get('search_query', '').strip()
        search_by = request.form.get('search_by', 'name')
        
        if search_query:
            if search_by == 'name':
                results = Person.query.filter(Person.name.ilike(f'%{search_query}%')).all()
            elif search_by == 'phone':
                results = Person.query.filter(Person.phone.ilike(f'%{search_query}%')).all()
            elif search_by == 'address':
                results = Person.query.filter(Person.address.ilike(f'%{search_query}%')).all()
            
            search_type = search_by
    
    return render_template('search.html', results=results, search_type=search_type)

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
    """Show statistics"""
    total = Person.query.count()
    today = Person.query.filter(
        db.func.date(Person.created_at) == datetime.today().date()
    ).count()
    
    return render_template('stats.html', total=total, today=today)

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