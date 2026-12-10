import argparse
import asyncio
import json
import logging

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.ai.wait_model import (
    MINIMUM_REAL_SAMPLES, RETRAIN_INCREMENT, WaitModel, count_recorded, recorded_samples, simulated_samples, train_model,
)
from app.core.config import load_settings
from app.database.connection import build_engine

logger = logging.getLogger(__name__)


def train_from_database(engine: Engine, model: WaitModel, *, force: bool = False) -> bool:
    previous = model.load()
    with Session(engine) as db:
        observed = count_recorded(db)
        if observed < MINIMUM_REAL_SAMPLES:
            return False
        if not force and previous and previous.source == "recorded" and observed < previous.observation_count + RETRAIN_INCREMENT:
            return False
        inputs, targets = recorded_samples(db)
    if len(inputs) < MINIMUM_REAL_SAMPLES:
        return False
    model.save(train_model(inputs, targets, "recorded", observed))
    return True


async def training_loop(engine: Engine, model: WaitModel, stop: asyncio.Event, interval: int) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            try:
                await asyncio.to_thread(train_from_database, engine, model)
            except Exception:
                logger.exception("Waiting-time retraining did not complete")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the waiting-time regression model")
    parser.add_argument("--source", choices=("recorded", "simulated"), default="recorded")
    parser.add_argument("--samples", type=int, default=1500, help="Number of simulated examples")
    args = parser.parse_args()
    settings = load_settings()
    model = WaitModel(settings.wait_model_dir)
    if model.path is None:
        parser.error("Set WAIT_MODEL_DIR to a writable, trusted model directory")

    if args.source == "simulated":
        if not MINIMUM_REAL_SAMPLES <= args.samples <= 10000:
            parser.error(f"Choose {MINIMUM_REAL_SAMPLES} to 10000 simulated examples")
        previous = model.load()
        if previous and previous.source == "recorded":
            parser.error("Use another model directory for simulated experiments")
        inputs, targets = simulated_samples(args.samples)
        model.save(train_model(inputs, targets, "simulated", 0))
    else:
        engine = build_engine(settings.database_url)
        try:
            if not train_from_database(engine, model, force=True):
                parser.error(f"Need at least {MINIMUM_REAL_SAMPLES} usable recorded waits")
        finally:
            engine.dispose()

    print(json.dumps(model.load().summary(), indent=2))


if __name__ == "__main__":
    main()
