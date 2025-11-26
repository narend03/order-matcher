"""
Utility functions for idempotency and request handling.
"""
import hashlib
import json
import uuid
from typing import Dict, Any


def generate_request_hash(request_body: Dict[str, Any]) -> str:
    """
    Generate a SHA256 hash of the request body for idempotency checking.
    """
    # Sort keys to ensure consistent hashing
    sorted_json = json.dumps(request_body, sort_keys=True)
    return hashlib.sha256(sorted_json.encode()).hexdigest()


def generate_job_id() -> str:
    """
    Generate a unique job ID (using UUID).
    """
    return str(uuid.uuid4())

