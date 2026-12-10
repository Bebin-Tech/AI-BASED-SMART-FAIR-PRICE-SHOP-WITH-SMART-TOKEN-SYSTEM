# Waiting-time prediction

Customers who are waiting in a shop queue see their estimated wait, expected service start, congestion, and the source of the estimate. The estimate refreshes when the queue position changes and every 30 seconds while the customer remains waiting. Government administrators can open Wait-time model to review the recorded sample count, data source, training and validation sizes, and model evaluation.

## Inputs and recorded outcomes

Migration 0007_wait_observations stores one feature snapshot at each QR check-in in ai_prediction_records. The eventual call time on the queue record supplies the observed wait. Records without a call time do not train the model. Historical service pace uses completed counter service intervals from the last 28 days. Recent pace uses the latest five usable intervals. Historical wait patterns use prior calls from the same shop and hour, with a 56-day lookback. The model also receives queue length, customers ahead, the time and weekday in India, active and occupied counters, and elapsed counter time.

The deployed queue has one active counter per shop. Each captured snapshot contains the inputs available at that time. The training pipeline uses the latest 5,000 usable observations, trains on the older 80%, and evaluates on the newest 20%. Queue records from before this migration contribute measured service durations where available, and training starts with records that have a feature snapshot.

## Train and evaluate

The scikit-learn pipeline imputes numeric inputs, encodes the weekday, and trains a random forest regressor. It reports MAE, RMSE, R², the 90th percentile of absolute validation errors, and the MAE of a queue-formula baseline on the same holdout. A trained model based on recorded waits is used when its validation MAE is at most the baseline MAE and the current queue falls within the supported training range. The customer view labels the 90th-percentile validation error when at least 30 validation cases exist for a recorded model. This is an empirical error summary.

The Compose stack stores the versioned model in its private waitmodels volume. It checks for sufficient data every 120 seconds by default. Training starts at 150 usable waits and repeats after at least 30 additional recorded calls. Set WAIT_TRAIN_SECONDS to 0 on replicas that should only serve predictions. Use a writable model directory trusted by the API process.

For manual training against observed queue history:

```powershell
docker compose exec api python -m app.ai.train_wait --source recorded
```

For an isolated simulated evaluation on the local backend:

```powershell
Set-Location backend
$env:WAIT_MODEL_DIR = Join-Path $PWD 'local-models/simulated-wait'
.venv/Scripts/python.exe -m app.ai.train_wait --source simulated --samples 1500
```

The Phase 9 simulation used 1,200 training rows and 300 validation rows. On that synthetic holdout, model MAE was 3.46 minutes, RMSE was 4.59 minutes, and R² was 0.987. The queue-formula baseline MAE was 2.60 minutes. These are simulated results. The local operational model directory starts empty.

## Fallback and access

When a model is missing, unusable, out of range, or performs worse than the baseline on recorded validation, the app estimates wait from customers ahead, recent service pace, and the serving counter's estimated remaining time. When no usable completed service durations exist, the fallback assumes four minutes per service. Congestion is low below four waiting customers per counter, moderate from four through seven, and high from eight.

- GET /api/v1/customer/bookings/{token_id}/wait-estimate returns an estimate only to the booking owner while that token is waiting.
- GET /api/v1/analytics/wait-model returns the model report and aggregate observed-wait count to government administrators.

Backend tests cover feature capture, labels, permissions, model persistence, the validation gate, and retraining thresholds. The live browser test uses a disposable PostgreSQL queue to verify the running fallback. UI fixtures separately check simulated labeling and the government metrics display.
