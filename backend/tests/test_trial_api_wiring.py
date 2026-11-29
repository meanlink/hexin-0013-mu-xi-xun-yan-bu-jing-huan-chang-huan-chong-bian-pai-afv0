import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("PROJECT_ID", "hexin-test")
os.environ.setdefault("JWT_SECRET", "x" * 48)
os.environ.setdefault("SEED_DEMO", "false")

from main import app  # noqa: E402

TRIAL_PATHS = {
    "/trial-sessions",
    "/trial-sessions/{session_id}",
    "/trial-sessions/{session_id}/bookings",
    "/trial-sessions/{session_id}/bookings/{booking_id}/cancel",
    "/trial-sessions/{session_id}/bookings/{booking_id}/practice",
}


def test_trial_routes_are_registered():
    schema = app.openapi()
    assert TRIAL_PATHS.issubset(schema["paths"].keys())


def test_trial_write_routes_require_auth_and_input_models():
    schema = app.openapi()
    bookings = schema["paths"]["/trial-sessions/{session_id}/bookings"]["post"]
    # Every protected route depends on the bearer identity dependency.
    assert bookings["security"] == [{"HTTPBearer": []}]
    body_ref = bookings["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    component = body_ref.rsplit("/", 1)[-1]
    assert component == "SubmitTrialBooking"
    props = schema["components"]["schemas"][component]["properties"]
    assert set(props) == {"show_code"}


def test_open_session_model_lists_shows_and_quota_bounds():
    schema = app.openapi()
    model = schema["components"]["schemas"]["OpenTrialSession"]
    props = set(model["properties"])
    assert {"venue", "venue_class", "trial_date", "slot_quota", "show_codes"} <= props
    assert model["required"] == ["venue", "venue_class", "trial_date", "slot_quota", "show_codes"]
