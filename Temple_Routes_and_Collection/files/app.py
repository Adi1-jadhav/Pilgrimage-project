"""
Flask Backend - Temple & Events API
Stack: Flask + PyMongo + Cloudinary
No Auth required
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from pymongo import MongoClient
from bson import ObjectId
import cloudinary
import cloudinary.uploader
from datetime import datetime
import uuid
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)

# ── MongoDB ────────────────────────────────────────────────────────────────────
client      = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db          = client[os.getenv("DB_NAME", "temple_db")]
temples_col = db["temples"]
events_col  = db["temple_events"]

# ── Cloudinary ─────────────────────────────────────────────────────────────────
cloudinary.config(
    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key    = os.getenv("CLOUDINARY_API_KEY"),
    api_secret = os.getenv("CLOUDINARY_API_SECRET"),
    secure     = True
)

# ── Helper ─────────────────────────────────────────────────────────────────────
def serialize(doc):
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc

def upload_to_cloudinary(file, folder: str) -> dict:
    result = cloudinary.uploader.upload(
        file,
        folder=folder,
        resource_type="image"
    )
    return {
        "url":       result["secure_url"],
        "public_id": result["public_id"],
        "is_primary": False
    }


# ══════════════════════════════════════════════════════════════════════════════
#  TEMPLE ROUTES
# ══════════════════════════════════════════════════════════════════════════════

# GET  /api/temples            → list all temples
# POST /api/temples            → create temple (with optional images)
# GET  /api/temples/<id>       → get single temple
# PUT  /api/temples/<id>       → update temple details
# DELETE /api/temples/<id>     → delete temple
# POST /api/temples/<id>/images → upload images for a temple
# DELETE /api/temples/<id>/images/<public_id> → delete a specific image

@app.route("/api/temples", methods=["GET"])
def get_all_temples():
    """
    GET /api/temples
    Query params:
      - search  : filter by temple_name (case-insensitive)
      - location: filter by location
      - page    : page number (default 1)
      - limit   : items per page (default 10)
    """
    search   = request.args.get("search", "").strip()
    location = request.args.get("location", "").strip()
    page     = int(request.args.get("page", 1))
    limit    = int(request.args.get("limit", 10))
    skip     = (page - 1) * limit

    query = {}
    if search:
        query["temple_name"] = {"$regex": search, "$options": "i"}
    if location:
        query["location"] = {"$regex": location, "$options": "i"}

    total   = temples_col.count_documents(query)
    temples = [serialize(t) for t in temples_col.find(query).skip(skip).limit(limit)]

    return jsonify({
        "success": True,
        "page": page,
        "limit": limit,
        "total": total,
        "data": temples
    }), 200


@app.route("/api/temples/<temple_id>", methods=["GET"])
def get_temple(temple_id):
    """GET /api/temples/<temple_id>"""
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404
    return jsonify({"success": True, "data": serialize(temple)}), 200


@app.route("/api/temples", methods=["POST"])
def create_temple():
    """
    POST /api/temples
    Content-Type: multipart/form-data
    Fields:
      - temple_name (required)
      - location    (required)
      - description
      - timings
      - main_deity
      - images[]    (optional, multiple files)
    """
    temple_name = request.form.get("temple_name", "").strip()
    location    = request.form.get("location", "").strip()

    if not temple_name or not location:
        return jsonify({"success": False, "message": "temple_name and location are required"}), 400

    # Upload images to Cloudinary
    uploaded_images = []
    files = request.files.getlist("images")
    for idx, file in enumerate(files):
        if file and file.filename:
            img_data = upload_to_cloudinary(file, folder="temples")
            if idx == 0:
                img_data["is_primary"] = True
            uploaded_images.append(img_data)

    now = datetime.utcnow()
    temple_doc = {
        "temple_id":   str(uuid.uuid4()),
        "temple_name": temple_name,
        "location":    location,
        "description": request.form.get("description", ""),
        "timings":     request.form.get("timings", ""),
        "main_deity":  request.form.get("main_deity", ""),
        "images":      uploaded_images,
        "created_at":  now,
        "updated_at":  now
    }

    result = temples_col.insert_one(temple_doc)
    temple_doc["_id"] = str(result.inserted_id)

    return jsonify({"success": True, "message": "Temple created", "data": temple_doc}), 201


@app.route("/api/temples/<temple_id>", methods=["PUT"])
def update_temple(temple_id):
    """
    PUT /api/temples/<temple_id>
    Content-Type: application/json
    Body (all optional):
      { temple_name, location, description, timings, main_deity }
    """
    body = request.get_json(silent=True) or {}
    allowed = ["temple_name", "location", "description", "timings", "main_deity"]
    updates = {k: v for k, v in body.items() if k in allowed}

    if not updates:
        return jsonify({"success": False, "message": "No valid fields to update"}), 400

    updates["updated_at"] = datetime.utcnow()
    result = temples_col.update_one({"temple_id": temple_id}, {"$set": updates})

    if result.matched_count == 0:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    updated = serialize(temples_col.find_one({"temple_id": temple_id}))
    return jsonify({"success": True, "message": "Temple updated", "data": updated}), 200


@app.route("/api/temples/<temple_id>", methods=["DELETE"])
def delete_temple(temple_id):
    """DELETE /api/temples/<temple_id>"""
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    # Remove images from Cloudinary
    for img in temple.get("images", []):
        cloudinary.uploader.destroy(img["public_id"])

    temples_col.delete_one({"temple_id": temple_id})
    # Also delete related events
    events_col.delete_many({"temple_id": temple_id})

    return jsonify({"success": True, "message": "Temple and its events deleted"}), 200


@app.route("/api/temples/<temple_id>/images", methods=["POST"])
def upload_temple_images(temple_id):
    """
    POST /api/temples/<temple_id>/images
    Content-Type: multipart/form-data
    Fields:
      - images[] (required, one or more files)
    """
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    files = request.files.getlist("images")
    if not files:
        return jsonify({"success": False, "message": "No images provided"}), 400

    existing_count = len(temple.get("images", []))
    new_images = []
    for idx, file in enumerate(files):
        if file and file.filename:
            img_data = upload_to_cloudinary(file, folder="temples")
            # First image becomes primary if temple has no images yet
            if existing_count == 0 and idx == 0:
                img_data["is_primary"] = True
            new_images.append(img_data)

    temples_col.update_one(
        {"temple_id": temple_id},
        {
            "$push": {"images": {"$each": new_images}},
            "$set":  {"updated_at": datetime.utcnow()}
        }
    )

    return jsonify({"success": True, "message": "Images uploaded", "data": new_images}), 201


@app.route("/api/temples/<temple_id>/images/<path:public_id>", methods=["DELETE"])
def delete_temple_image(temple_id, public_id):
    """DELETE /api/temples/<temple_id>/images/<public_id>"""
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    # Remove from Cloudinary
    cloudinary.uploader.destroy(public_id)

    temples_col.update_one(
        {"temple_id": temple_id},
        {
            "$pull": {"images": {"public_id": public_id}},
            "$set":  {"updated_at": datetime.utcnow()}
        }
    )

    return jsonify({"success": True, "message": "Image deleted"}), 200


# ══════════════════════════════════════════════════════════════════════════════
#  TEMPLE EVENTS ROUTES
# ══════════════════════════════════════════════════════════════════════════════

# GET  /api/temples/<id>/events      → list all events for a temple
# GET  /api/events/<event_id>        → get single event
# POST /api/temples/<id>/events      → create event under a temple
# PUT  /api/events/<event_id>        → update event
# DELETE /api/events/<event_id>      → delete event
# POST /api/events/<event_id>/images → upload images for an event

@app.route("/api/temples/<temple_id>/events", methods=["GET"])
def get_temple_events(temple_id):
    """
    GET /api/temples/<temple_id>/events
    Query params:
      - crowd_level : low | medium | high
      - from_date   : YYYY-MM-DD
      - to_date     : YYYY-MM-DD
    """
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    query = {"temple_id": temple_id}

    crowd_level = request.args.get("crowd_level", "").strip()
    if crowd_level:
        query["expected_crowd_level"] = crowd_level

    from_date = request.args.get("from_date")
    to_date   = request.args.get("to_date")
    if from_date or to_date:
        date_filter = {}
        if from_date:
            date_filter["$gte"] = datetime.strptime(from_date, "%Y-%m-%d")
        if to_date:
            date_filter["$lte"] = datetime.strptime(to_date, "%Y-%m-%d")
        query["start_date"] = date_filter

    events = [serialize(e) for e in events_col.find(query).sort("start_date", 1)]
    return jsonify({"success": True, "total": len(events), "data": events}), 200


@app.route("/api/events/<event_id>", methods=["GET"])
def get_event(event_id):
    """GET /api/events/<event_id>"""
    event = events_col.find_one({"event_id": event_id})
    if not event:
        return jsonify({"success": False, "message": "Event not found"}), 404
    return jsonify({"success": True, "data": serialize(event)}), 200


@app.route("/api/temples/<temple_id>/events", methods=["POST"])
def create_event(temple_id):
    """
    POST /api/temples/<temple_id>/events
    Content-Type: multipart/form-data
    Fields:
      - event_name           (required)
      - start_date           (required, YYYY-MM-DD)
      - end_date             (required, YYYY-MM-DD)
      - expected_crowd_level (required: low | medium | high)
      - description
      - images[]             (optional)
    """
    temple = temples_col.find_one({"temple_id": temple_id})
    if not temple:
        return jsonify({"success": False, "message": "Temple not found"}), 404

    event_name   = request.form.get("event_name", "").strip()
    start_date   = request.form.get("start_date", "").strip()
    end_date     = request.form.get("end_date", "").strip()
    crowd_level  = request.form.get("expected_crowd_level", "").strip()

    if not all([event_name, start_date, end_date, crowd_level]):
        return jsonify({
            "success": False,
            "message": "event_name, start_date, end_date and expected_crowd_level are required"
        }), 400

    if crowd_level not in ("low", "medium", "high"):
        return jsonify({"success": False, "message": "expected_crowd_level must be low | medium | high"}), 400

    try:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt   = datetime.strptime(end_date,   "%Y-%m-%d")
    except ValueError:
        return jsonify({"success": False, "message": "Dates must be in YYYY-MM-DD format"}), 400

    if end_dt < start_dt:
        return jsonify({"success": False, "message": "end_date cannot be before start_date"}), 400

    # Upload event images
    uploaded_images = []
    files = request.files.getlist("images")
    for idx, file in enumerate(files):
        if file and file.filename:
            img_data = upload_to_cloudinary(file, folder=f"events/{temple_id}")
            if idx == 0:
                img_data["is_primary"] = True
            uploaded_images.append(img_data)

    now = datetime.utcnow()
    event_doc = {
        "event_id":             str(uuid.uuid4()),
        "event_name":           event_name,
        "start_date":           start_dt,
        "end_date":             end_dt,
        "expected_crowd_level": crowd_level,
        "description":          request.form.get("description", ""),
        "temple_id":            temple_id,
        "images":               uploaded_images,
        "created_at":           now,
        "updated_at":           now
    }

    result = events_col.insert_one(event_doc)
    event_doc["_id"] = str(result.inserted_id)
    event_doc["start_date"] = str(start_dt.date())
    event_doc["end_date"]   = str(end_dt.date())

    return jsonify({"success": True, "message": "Event created", "data": event_doc}), 201


@app.route("/api/events/<event_id>", methods=["PUT"])
def update_event(event_id):
    """
    PUT /api/events/<event_id>
    Content-Type: application/json
    Body (all optional):
      { event_name, start_date, end_date, expected_crowd_level, description }
    """
    body    = request.get_json(silent=True) or {}
    allowed = ["event_name", "description", "expected_crowd_level"]
    updates = {k: v for k, v in body.items() if k in allowed}

    if "start_date" in body:
        updates["start_date"] = datetime.strptime(body["start_date"], "%Y-%m-%d")
    if "end_date" in body:
        updates["end_date"] = datetime.strptime(body["end_date"], "%Y-%m-%d")
    if "expected_crowd_level" in updates and updates["expected_crowd_level"] not in ("low","medium","high"):
        return jsonify({"success": False, "message": "expected_crowd_level must be low | medium | high"}), 400

    if not updates:
        return jsonify({"success": False, "message": "No valid fields to update"}), 400

    updates["updated_at"] = datetime.utcnow()
    result = events_col.update_one({"event_id": event_id}, {"$set": updates})

    if result.matched_count == 0:
        return jsonify({"success": False, "message": "Event not found"}), 404

    updated = serialize(events_col.find_one({"event_id": event_id}))
    return jsonify({"success": True, "message": "Event updated", "data": updated}), 200


@app.route("/api/events/<event_id>", methods=["DELETE"])
def delete_event(event_id):
    """DELETE /api/events/<event_id>"""
    event = events_col.find_one({"event_id": event_id})
    if not event:
        return jsonify({"success": False, "message": "Event not found"}), 404

    for img in event.get("images", []):
        cloudinary.uploader.destroy(img["public_id"])

    events_col.delete_one({"event_id": event_id})
    return jsonify({"success": True, "message": "Event deleted"}), 200


@app.route("/api/events/<event_id>/images", methods=["POST"])
def upload_event_images(event_id):
    """
    POST /api/events/<event_id>/images
    Content-Type: multipart/form-data
    Fields: images[] (one or more files)
    """
    event = events_col.find_one({"event_id": event_id})
    if not event:
        return jsonify({"success": False, "message": "Event not found"}), 404

    files = request.files.getlist("images")
    if not files:
        return jsonify({"success": False, "message": "No images provided"}), 400

    existing_count = len(event.get("images", []))
    new_images = []
    for idx, file in enumerate(files):
        if file and file.filename:
            img_data = upload_to_cloudinary(file, folder=f"events/{event['temple_id']}")
            if existing_count == 0 and idx == 0:
                img_data["is_primary"] = True
            new_images.append(img_data)

    events_col.update_one(
        {"event_id": event_id},
        {
            "$push": {"images": {"$each": new_images}},
            "$set":  {"updated_at": datetime.utcnow()}
        }
    )
    return jsonify({"success": True, "message": "Images uploaded", "data": new_images}), 201


# ── Run ─────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)
