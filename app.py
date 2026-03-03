from flask import Flask, jsonify, request
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt
from functools import wraps
from pymongo import MongoClient

app = Flask(__name__)

# IMPORTANT: Change this to a secure random string in production!
app.config['JWT_SECRET_KEY'] = 'super-secret-pilgrimage-key'  
jwt = JWTManager(app)

# MongoDB Configuration
# Replace the connection string with your actual MongoDB URI (e.g., MongoDB Atlas or local MongoDB)
client = MongoClient("mongodb://localhost:27017/")
db = client.pilgrimage_db

# Example structure for your MongoDB: 
# The users are stored in the "users" collection with documents like:
# { "username": "admin", "password": "hashed_password", "role": "admin" }

# --- 1. Custom Decorator for Role Checking ---
def role_required(allowed_roles):
    """
    A decorator to restrict endpoint access based on user roles.
    """
    def wrapper(fn):
        @wraps(fn)
        @jwt_required() # This ensures a valid token is present first
        def decorator(*args, **kwargs):
            claims = get_jwt()
            user_role = claims.get("role")
            
            if not user_role or user_role not in allowed_roles:
                return jsonify(msg=f"Access forbidden: User with role '{user_role}' does not have required permissions."), 403
            
            return fn(*args, **kwargs)
        return decorator
    return wrapper

# --- 2. Login & Token Generation ---
@app.route('/api/login', methods=['POST'])
def login():
    """
    Endpoint for users to login and receive a JWT.
    Valid roles for the project are: admin, guide, user, hotel_owner.
    """
    username = request.json.get('username', None)
    password = request.json.get('password', None)
    
    # Query MongoDB to find the user in the 'users' collection
    users_collection = db.users
    user = users_collection.find_one({"username": username})
    
    if user and user.get("password") == password:
         user_role = user.get("role")
    else:
        return jsonify({"msg": "Bad username or password"}), 401

    # Inject the role into the JWT claims so it's stored in the token.
    additional_claims = {"role": user_role}
    access_token = create_access_token(identity=username, additional_claims=additional_claims)
    
    return jsonify({
        "access_token": access_token, 
        "role": user_role,
        "username": username
    }), 200


# --- 3. Example Protected Routes Based on Roles ---

@app.route('/api/admin-dashboard', methods=['GET'])
@role_required(['admin']) # ONLY admins can access this page
def admin_data():
    return jsonify(message="Welcome Admin! You have access to system stats and user management.")

@app.route('/api/hotel-pages', methods=['GET'])
@role_required(['admin', 'hotel_owner']) # Admins and hotel owners can access
def hotel_data():
    return jsonify(message="Welcome to the hotel owner portal. Here you can add and manage nearby hotels.")

@app.route('/api/guide-pages', methods=['GET'])
@role_required(['admin', 'guide']) # Admins and guides can access
def guide_data():
    return jsonify(message="Welcome Tour Guide! Here you can manage your tour schedules.")

@app.route('/api/temple-info', methods=['GET'])
@role_required(['admin', 'guide', 'user', 'hotel_owner']) # Everyone logged in can access
def general_info():
    return jsonify(message="Temple information, crowd prediction, and nearby places.")

if __name__ == '__main__':
    # Running the app locally on port 5000
    app.run(debug=True, port=5000)
