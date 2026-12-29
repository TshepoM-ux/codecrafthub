"""
CodeCraftHub - Simple Flask REST API

This application provides CRUD operations for courses and stores
course data in a local JSON file named courses.json.

Run with:

    python app.py

The API will be available at:

    http://127.0.0.1:5000
"""

from datetime import date, datetime, timezone
import json
from pathlib import Path

from flask import Flask, jsonify, request


# Create the Flask application
app = Flask(__name__)


# Store courses.json in the same directory as this app.py file.
# This avoids problems caused by running the application from another folder.
DATA_FILE = Path(__file__).resolve().parent / "courses.json"


# These are the only valid status values for a course.
VALID_STATUSES = {
    "Not Started",
    "In Progress",
    "Completed",
}


# Required fields when creating or replacing a course.
REQUIRED_FIELDS = {
    "name",
    "description",
    "target_date",
    "status",
}


class StorageError(Exception):
    """Custom exception for JSON file read/write problems."""


def ensure_data_file_exists():
    """
    Create courses.json automatically if it does not already exist.

    The file starts with an empty JSON list because courses will be
    stored as a list of objects.
    """
    try:
        if not DATA_FILE.exists():
            DATA_FILE.write_text("[]", encoding="utf-8")
    except OSError as error:
        raise StorageError(
            f"Unable to create data file: {error}"
        ) from error


def load_courses():
    """
    Read and return all courses from courses.json.

    Returns:
        list: A list of course dictionaries.

    Raises:
        StorageError: If the file cannot be read or contains invalid JSON.
    """
    ensure_data_file_exists()

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            courses = json.load(file)

        # The JSON file should contain a list of courses.
        if not isinstance(courses, list):
            raise StorageError(
                "The data file must contain a JSON list."
            )

        return courses

    except json.JSONDecodeError as error:
        raise StorageError(
            f"The data file contains invalid JSON: {error}"
        ) from error

    except OSError as error:
        raise StorageError(
            f"Unable to read data file: {error}"
        ) from error


def save_courses(courses):
    """
    Save all courses to courses.json.

    Args:
        courses (list): The list of course dictionaries.

    Raises:
        StorageError: If the file cannot be written.
    """
    try:
        with DATA_FILE.open("w", encoding="utf-8") as file:
            json.dump(courses, file, indent=2)
            file.write("\n")

    except OSError as error:
        raise StorageError(
            f"Unable to write data file: {error}"
        ) from error


def get_next_course_id(courses):
    """
    Generate the next course ID.

    The first course receives ID 1. If courses have been deleted,
    IDs are not reused.
    """
    if not courses:
        return 1

    return max(course.get("id", 0) for course in courses) + 1


def get_current_timestamp():
    """
    Return the current UTC time in ISO 8601 format.

    Example:
        2026-12-29T15:30:00.123456Z
    """
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def validate_course_data(data, require_all_fields=True):
    """
    Validate course data sent by the client.

    Args:
        data (dict): JSON request body.
        require_all_fields (bool): Whether all required fields are needed.

    Returns:
        str or None: An error message, or None if the data is valid.
    """
    if not isinstance(data, dict):
        return "Request body must be a JSON object."

    if require_all_fields:
        missing_fields = [
            field for field in REQUIRED_FIELDS
            if field not in data
        ]

        if missing_fields:
            return (
                "Missing required fields: "
                + ", ".join(sorted(missing_fields))
            )

    # Validate the name if it was provided.
    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return "name is required and must be a non-empty string."

    # Validate the description if it was provided.
    if "description" in data:
        if (
            not isinstance(data["description"], str)
            or not data["description"].strip()
        ):
            return (
                "description is required and must be "
                "a non-empty string."
            )

    # Validate the status if it was provided.
    if "status" in data:
        if data["status"] not in VALID_STATUSES:
            return (
                "Invalid status. Status must be one of: "
                + ", ".join(sorted(VALID_STATUSES))
            )

    # Validate the target date if it was provided.
    if "target_date" in data:
        target_date = data["target_date"]

        if not isinstance(target_date, str):
            return "target_date must be a string in YYYY-MM-DD format."

        try:
            parsed_date = date.fromisoformat(target_date)

            # This extra check prevents values such as dates with a
            # time component from being accepted.
            if parsed_date.isoformat() != target_date:
                return (
                    "target_date must use the YYYY-MM-DD format."
                )

        except ValueError:
            return "target_date must use the YYYY-MM-DD format."

    return None


def find_course(courses, course_id):
    """
    Find one course by its ID.

    Returns:
        dict or None: The matching course, if found.
    """
    return next(
        (
            course
            for course in courses
            if course.get("id") == course_id
        ),
        None,
    )


@app.errorhandler(StorageError)
def handle_storage_error(error):
    """
    Return a JSON response when a file read/write error occurs.
    """
    return jsonify({
        "error": str(error)
    }), 500


@app.route("/api/courses", methods=["POST"])
def create_course():
    """
    Add a new course.

    Endpoint:
        POST /api/courses
    """
    data = request.get_json(silent=True)

    validation_error = validate_course_data(
        data,
        require_all_fields=True
    )

    if validation_error:
        return jsonify({
            "error": validation_error
        }), 400

    courses = load_courses()

    new_course = {
        "id": get_next_course_id(courses),
        "name": data["name"].strip(),
        "description": data["description"].strip(),
        "target_date": data["target_date"],
        "status": data["status"],
        "created_at": get_current_timestamp(),
    }

    courses.append(new_course)
    save_courses(courses)

    return jsonify(new_course), 201


@app.route("/api/courses", methods=["GET"])
def get_all_courses():
    """
    Return all courses.

    Endpoint:
        GET /api/courses
    """
    courses = load_courses()

    return jsonify(courses), 200

@app.route("/api/courses/stats", methods=["GET"])
def get_course_stats():
    """
    Return statistics about all courses.

    Endpoint:
        GET /api/courses/stats
    """
    courses = load_courses()

    # Count courses for each supported status.
    status_counts = {
        "Not Started": 0,
        "In Progress": 0,
        "Completed": 0,
    }

    for course in courses:
        status = course.get("status")

        if status in status_counts:
            status_counts[status] += 1

    return jsonify({
        "total_courses": len(courses),
        "by_status": status_counts,
    }), 200


@app.route("/api/courses/<int:course_id>", methods=["GET"])
def get_single_course(course_id):
    """
    Return one course by ID.

    Endpoint:
        GET /api/courses/<id>
    """
    courses = load_courses()
    course = find_course(courses, course_id)

    if course is None:
        return jsonify({
            "error": "Course not found."
        }), 404

    return jsonify(course), 200


@app.route("/api/courses/<int:course_id>", methods=["PUT"])
def update_course(course_id):
    """
    Replace all editable fields for an existing course.

    The ID and created_at values cannot be changed.

    Endpoint:
        PUT /api/courses/<id>
    """
    data = request.get_json(silent=True)

    validation_error = validate_course_data(
        data,
        require_all_fields=True
    )

    if validation_error:
        return jsonify({
            "error": validation_error
        }), 400

    courses = load_courses()
    course = find_course(courses, course_id)

    if course is None:
        return jsonify({
            "error": "Course not found."
        }), 404

    # Update only the editable fields.
    course["name"] = data["name"].strip()
    course["description"] = data["description"].strip()
    course["target_date"] = data["target_date"]
    course["status"] = data["status"]

    save_courses(courses)

    return jsonify(course), 200


@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course(course_id):
    """
    Delete an existing course.

    Endpoint:
        DELETE /api/courses/<id>
    """
    courses = load_courses()
    course = find_course(courses, course_id)

    if course is None:
        return jsonify({
            "error": "Course not found."
        }), 404

    # Create a new list without the selected course.
    remaining_courses = [
        current_course
        for current_course in courses
        if current_course.get("id") != course_id
    ]

    save_courses(remaining_courses)

    return jsonify({
        "message": "Course deleted successfully."
    }), 200


@app.errorhandler(404)
def handle_route_not_found(error):
    """
    Handle requests to routes that do not exist.
    """
    return jsonify({
        "error": "Endpoint not found."
    }), 404


@app.errorhandler(405)
def handle_method_not_allowed(error):
    """
    Handle HTTP methods that are not supported by an endpoint.
    """
    return jsonify({
        "error": "HTTP method not allowed for this endpoint."
    }), 405


if __name__ == "__main__":
    # Create courses.json before starting the server.
    # This is also done automatically whenever data is loaded.
    ensure_data_file_exists()

    # Debug mode is useful while learning.
    # For production, use a production WSGI server and disable debug mode.
    app.run(debug=True)