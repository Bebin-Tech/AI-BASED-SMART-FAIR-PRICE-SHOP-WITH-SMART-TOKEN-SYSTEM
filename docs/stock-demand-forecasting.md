# Stock demand forecasting

Shop admins open the Stock demand forecast page and choose an assigned shop. The report shows on-hand inventory, fulfilled distribution this month, remaining demand, projected shortage, and recommended replenishment. A commodity's detail view shows the forecast method, next-month projection, and monthly utilization. Download forecast CSV exports the current commodity search across all pages. Government administrators can access authorized shop forecasts through the API.

## History and forecast method

The input series comes from recorded distribution receipt items grouped by their shop, commodity, and entitlement month. It measures fulfilled distribution. A stockout can suppress recorded distribution, and customer demand that was never fulfilled is outside the series.

A forecast requires at least three consecutive completed calendar months with a recorded distribution. The history window is at most 12 completed months. The forecast uses the three most recent months as its baseline. With at least six months, a Ridge trend competes against the baseline in rolling one-month-ahead validation. The trend is used when its mean absolute error is lower. Forecast quantities are nonnegative and rounded to three fractional digits.

Current-month distributions are never used to fit the model. They reduce the forecast remainder. The next-month projection is displayed separately from the current-month reorder recommendation.

| Value | Calculation |
| --- | --- |
| Expected remaining demand | Monthly forecast minus quantities already distributed this month, floored at zero. |
| Projected shortage | Expected remaining demand minus available stock, floored at zero. |
| Recommended replenishment | Expected remaining demand plus the low-stock threshold minus available stock, floored at zero. |
| Low stock | Available inventory is at or below its configured threshold. |

If there is insufficient history, the app still shows available stock, recorded distributions, and low-stock alerts. Forecast fields stay empty.

## Monthly stock utilization

The chart and ledger table cover completed calendar months in India. Opening stock is the sum of movements before the month begins. Available stock for utilization is opening stock plus receipts and net adjustments. Utilization is the issued quantity divided by available stock, shown as a percentage. A zero or negative denominator leaves the percentage blank. The closing balance subtracts issued stock from available stock. Current-month forecast inputs and stock ledger utilization use their respective receipt and movement dates.

## API and verification

| Endpoint | Purpose |
| --- | --- |
| GET /api/v1/shops/{shop_id}/demand-forecast | Filter and paginate forecast rows for an authorized shop. |
| GET /api/v1/shops/{shop_id}/demand-forecast/{commodity_id} | Get one configured commodity's projection and utilization history. |
| GET /api/v1/shops/{shop_id}/demand-forecast.csv | Export the shop report as CSV. |

Migration 0008_demand_forecast indexes distribution history by shop and month. The operational app starts with its own recorded data. Tests use disposable historical receipts and ledger movements to check expected values, model selection, CSV formatting, and authorization.

To run the simulated-history PostgreSQL and browser verification against Compose:

```powershell
$run = node -e "console.log(require('node:crypto').randomBytes(6).toString('hex'))"
try {
    $env:FPS_E2E_FORECAST_FIXTURE = Get-Content -Raw backend/tests/postgres_demand_smoke.py |
        docker compose exec -T api python - prepare $run
    if ($LASTEXITCODE -ne 0) { throw 'Forecast smoke checks or fixture setup failed' }
    $env:FPS_E2E_BASE_URL = 'http://localhost:5173'
    npm.cmd --prefix frontend run test:e2e -- demand-forecast.spec.js
    if ($LASTEXITCODE -ne 0) { throw 'Forecast browser tests failed' }
}
finally {
    Remove-Item Env:FPS_E2E_FORECAST_FIXTURE, Env:FPS_E2E_BASE_URL -ErrorAction SilentlyContinue
    Get-Content -Raw backend/tests/postgres_demand_smoke.py | docker compose exec -T api python - cleanup $run
}
```
