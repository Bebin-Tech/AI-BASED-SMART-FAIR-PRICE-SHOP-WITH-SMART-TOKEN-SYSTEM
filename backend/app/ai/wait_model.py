import logging
import math
import os
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.features import MAX_WAIT_MINUTES, WaitFeatures, duration_minutes, heuristic
from app.models.prediction import WaitObservation
from app.models.queue import QueueRecord

MINIMUM_REAL_SAMPLES = 150
RETRAIN_INCREMENT = 30
MAX_TRAINING_ROWS = 5000
ARTIFACT_VERSION = 1
FEATURE_COLUMNS = tuple(field.name for field in fields(WaitFeatures))
logger = logging.getLogger(__name__)


@dataclass
class WaitArtifact:
    version: int
    source: str
    trained_at: str
    observation_count: int
    training_rows: int
    validation_rows: int
    mae: float
    fallback_mae: float
    rmse: float
    r_squared: float | None
    p90_error: float
    max_ahead: int
    max_recent_service: float
    pipeline: Pipeline

    def summary(self) -> dict:
        report = {field.name: getattr(self, field.name) for field in fields(self) if field.name != "pipeline"}
        return {**report, "prediction_enabled": self.prediction_enabled}

    @property
    def prediction_enabled(self) -> bool:
        return self.source == "simulated" or self.mae <= self.fallback_mae


def recorded_query():
    return select(WaitObservation.features, WaitObservation.observed_at, QueueRecord.called_at).join(
        QueueRecord, QueueRecord.id == WaitObservation.queue_id,
    ).where(QueueRecord.called_at >= WaitObservation.observed_at)


def count_recorded(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(recorded_query().subquery())) or 0


def recorded_samples(db: Session) -> tuple[list[dict], list[float]]:
    rows = list(db.execute(recorded_query().order_by(
        WaitObservation.observed_at.desc(), WaitObservation.queue_id.desc(),
    ).limit(MAX_TRAINING_ROWS)))
    inputs = []
    targets = []
    for features, start, end in reversed(rows):
        minutes = duration_minutes(start, end)
        if minutes <= MAX_WAIT_MINUTES and set(features) == set(FEATURE_COLUMNS):
            inputs.append(features)
            targets.append(minutes)
    return inputs, targets


def simulated_samples(size: int) -> tuple[list[dict], list[float]]:
    rng = np.random.default_rng(42)
    inputs = []
    targets = []
    for index in range(size):
        ahead = int(rng.integers(0, 23))
        service = float(rng.uniform(2, 8))
        recent = max(1.0, service + rng.normal(0, 0.8))
        occupied = int(rng.random() < 0.85)
        hour = float(rng.uniform(8, 18))
        features = WaitFeatures(
            queue_length=ahead + 1 + int(rng.integers(0, 5)), customers_ahead=ahead,
            historical_service_minutes=service, recent_service_minutes=recent,
            serving_elapsed_minutes=float(rng.uniform(0, recent)) if occupied else 0.0,
            busy_counters=occupied, hour=hour, weekday=(index // 60) % 7,
            historical_hour_wait_minutes=float(rng.uniform(5, 30)), active_counters=1,
        )
        noise = rng.normal(0, 1.4 + ahead / 6)
        target = max(0.0, heuristic(features) + noise)
        inputs.append(asdict(features))
        targets.append(float(target))
    return inputs, targets


def train_model(inputs: list[dict], targets: list[float], source: str, observation_count: int) -> WaitArtifact:
    if len(inputs) != len(targets) or len(inputs) < MINIMUM_REAL_SAMPLES:
        raise ValueError(f"Need at least {MINIMUM_REAL_SAMPLES} usable examples with matching targets")
    split = int(len(inputs) * 0.8)
    frame = pd.DataFrame(inputs, columns=FEATURE_COLUMNS)
    values = np.asarray(targets, dtype=float)
    training = frame.iloc[:split]
    numeric = [column for column in FEATURE_COLUMNS if column != "weekday"]
    pipeline = Pipeline([
        ("preprocessing", ColumnTransformer([
            ("numeric", SimpleImputer(strategy="median"), numeric),
            ("weekday", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["weekday"]),
        ])),
        ("regression", RandomForestRegressor(n_estimators=80, max_depth=10, min_samples_leaf=2, random_state=42, n_jobs=1)),
    ])
    pipeline.fit(training, values[:split])
    actual = values[split:]
    predicted = pipeline.predict(frame.iloc[split:])
    baseline = [heuristic(WaitFeatures(**row)) for row in inputs[split:]]
    score = float(r2_score(actual, predicted)) if np.var(actual) > 0 else None
    return WaitArtifact(
        version=ARTIFACT_VERSION, source=source, trained_at=datetime.now(UTC).isoformat(),
        observation_count=observation_count, training_rows=split, validation_rows=len(actual),
        mae=float(mean_absolute_error(actual, predicted)), fallback_mae=float(mean_absolute_error(actual, baseline)),
        rmse=float(root_mean_squared_error(actual, predicted)),
        r_squared=score, p90_error=float(np.quantile(np.abs(actual - predicted), 0.9)),
        max_ahead=int(training["customers_ahead"].max()),
        max_recent_service=float(training["recent_service_minutes"].max()), pipeline=pipeline,
    )


class WaitModel:
    def __init__(self, directory: str | None):
        self.path = Path(directory) / "waiting-time.joblib" if directory else None
        self._artifact = None
        self._mtime = None
        self._lock = Lock()

    def load(self) -> WaitArtifact | None:
        if self.path is None:
            return None
        with self._lock:
            try:
                mtime = self.path.stat().st_mtime_ns
            except OSError:
                self._artifact = self._mtime = None
                return None
            if mtime != self._mtime:
                self._mtime = mtime
                try:
                    artifact = joblib.load(self.path)
                    if not isinstance(artifact, WaitArtifact) or artifact.version != ARTIFACT_VERSION:
                        raise ValueError("Unsupported model artifact")
                    self._artifact = artifact
                except Exception:
                    self._artifact = None
                    logger.warning("Waiting-time model could not be loaded")
            return self._artifact

    def save(self, artifact: WaitArtifact) -> None:
        if self.path is None:
            raise ValueError("Set WAIT_MODEL_DIR before training")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent, suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
        try:
            joblib.dump(artifact, temporary)
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def predict(self, features: WaitFeatures) -> tuple[float, str, float | None]:
        artifact = self.load()
        if features.customers_ahead == 0 and features.busy_counters == 0:
            return 0.0, "fallback", None
        if (artifact and artifact.prediction_enabled and features.customers_ahead <= artifact.max_ahead
                and features.recent_service_minutes <= artifact.max_recent_service):
            try:
                frame = pd.DataFrame([asdict(features)], columns=FEATURE_COLUMNS)
                prediction = float(artifact.pipeline.predict(frame)[0])
                if math.isfinite(prediction):
                    interval = artifact.p90_error if artifact.source == "recorded" and artifact.validation_rows >= 30 else None
                    return min(MAX_WAIT_MINUTES, max(0.0, prediction)), artifact.source, interval
            except Exception:
                logger.warning("Waiting-time estimation fell back to the queue calculation")
        return min(MAX_WAIT_MINUTES, heuristic(features)), "fallback", None
