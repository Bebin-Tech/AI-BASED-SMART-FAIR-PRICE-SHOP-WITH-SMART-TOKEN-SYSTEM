from dataclasses import asdict, replace
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import train_wait
from app.ai.features import WaitFeatures, congestion, heuristic
from app.ai.wait_model import MINIMUM_REAL_SAMPLES, RETRAIN_INCREMENT, WaitModel, recorded_samples, simulated_samples, train_model
from app.models.prediction import WaitObservation
from test_booking import CUSTOMER, SHOPS, fixture
from test_inventory import catalog_admin
from test_queue import join_queue, prepare_queue


def test_fallback_and_model_artifact_roundtrip(tmp_path):
    features = WaitFeatures(5, 4, 4.0, 4.5, 2.0, 1, 11.5, 3, 12.0, 1)
    assert heuristic(features) == 20.5
    assert congestion(features) == "MODERATE"
    store = WaitModel(str(tmp_path))
    assert store.predict(features) == (20.5, "fallback", None)

    inputs, targets = simulated_samples(320)
    assert simulated_samples(320) == (inputs, targets)
    demo = train_model(inputs, targets, "simulated", 0)
    assert demo.training_rows == 256 and demo.validation_rows == 64
    assert 0 <= demo.mae <= demo.rmse
    assert demo.r_squared is not None and demo.r_squared > 0.8
    store.save(demo)
    reloaded = WaitModel(str(tmp_path))
    known = WaitFeatures(**inputs[0])
    estimate, source, error = reloaded.predict(known)
    assert estimate >= 0 and source == "simulated" and error is None
    unusual = replace(known, customers_ahead=100)
    assert reloaded.predict(unusual)[1] == "fallback"
    reloaded.path.write_bytes(b"not a model")
    assert reloaded.predict(features) == (20.5, "fallback", None)


def test_recorded_training_threshold_retraining_and_validation_gate(fixture, tmp_path, monkeypatch):
    client, *_ = fixture
    store = WaitModel(str(tmp_path))
    inputs, _ = simulated_samples(MINIMUM_REAL_SAMPLES + RETRAIN_INCREMENT)
    # Controlled outcomes exercise the recorded-data branch without writing fake history into the app database.
    targets = [row["customers_ahead"] * 2.0 + 5 for row in inputs]
    observed = [MINIMUM_REAL_SAMPLES - 1]
    monkeypatch.setattr(train_wait, "count_recorded", lambda _: observed[0])
    monkeypatch.setattr(train_wait, "recorded_samples", lambda _: (inputs[:observed[0]], targets[:observed[0]]))
    assert not train_wait.train_from_database(client.app.state.engine, store)
    observed[0] += 1
    assert train_wait.train_from_database(client.app.state.engine, store)
    report = store.load()
    assert report.source == "recorded"
    assert report.prediction_enabled and report.fallback_mae > report.mae
    assert report.observation_count == MINIMUM_REAL_SAMPLES
    features = WaitFeatures(**inputs[0])
    assert store.predict(features)[1:] == ("recorded", report.p90_error)
    assert not train_wait.train_from_database(client.app.state.engine, store)
    observed[0] += RETRAIN_INCREMENT
    assert train_wait.train_from_database(client.app.state.engine, store)
    assert store.load().observation_count == observed[0]
    store.save(replace(store.load(), mae=500.0))
    assert store.predict(features)[1] == "fallback"


def test_live_estimate_is_scoped_and_uses_observed_wait_labels(fixture):
    client, shop, _, clock, _, staff, _, alice, bob, alice_booking, bob_booking = prepare_queue(fixture)
    alice_url = f"{CUSTOMER}/bookings/{alice_booking['id']}/wait-estimate"
    bob_url = f"{CUSTOMER}/bookings/{bob_booking['id']}/wait-estimate"
    analytics = "/api/v1/analytics/wait-model"
    government = catalog_admin(client)

    assert client.get(bob_url, headers=alice).status_code == 404
    assert client.get(bob_url, headers=bob).json() is None
    assert client.get(analytics, headers=staff).status_code == 403
    assert client.get(analytics, headers=government).json() == {
        "recorded_waits": 0, "minimum_training_waits": MINIMUM_REAL_SAMPLES, "model": None,
    }
    assert join_queue(client, shop, staff, alice_booking).status_code == 200
    clock[0] = datetime.fromisoformat(bob_booking["starts_at"])
    assert join_queue(client, shop, staff, bob_booking).status_code == 200
    result = client.get(bob_url, headers=bob).json()
    assert result["source"] == "fallback"
    assert result["estimated_minutes"] == 4.0
    assert result["congestion"] == "LOW" and result["validation_error_p90_minutes"] is None
    assert client.post(f"{SHOPS}/{shop}/queue/call-next", headers=staff).status_code == 200
    assert client.get(alice_url, headers=alice).json() is None
    with Session(client.app.state.engine) as db:
        observations = list(db.scalars(select(WaitObservation).order_by(WaitObservation.observed_at)))
        assert [row.features["customers_ahead"] for row in observations] == [0, 1]
        inputs, targets = recorded_samples(db)
        assert len(inputs) == 1
        assert targets == [60.0]
        assert set(inputs[0]) == set(asdict(WaitFeatures(0, 0, 4, 4, 0, 0, 10, 1, 0, 1)))
    assert client.get(analytics, headers=government).json()["recorded_waits"] == 1
