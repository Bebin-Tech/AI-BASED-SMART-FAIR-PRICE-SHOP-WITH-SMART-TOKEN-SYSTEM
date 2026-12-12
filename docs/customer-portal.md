# Customer portal

Sign in as a customer to edit your profile, register a ration card, find ration shops, and view your current-month allocations. Search accepts shop name, shop code, internal shop ID, district, locality, taluk, and address. Use the district filter to narrow the results. The list shows working hours when available.

## Configuration

Set a distinct RATION_CARD_KEY on FastAPI using 32 or more random bytes. Keep the same key while the database contains card registrations. The service uses it with HMAC-SHA256 to detect duplicate normalized card numbers. Card records hold the digest and the last four characters. Customers see a masked value and can update household size. Card replacement requires a separate operator workflow because entitlements depend on the registered card identity.

The project treats customer-entered card and household details as self-reported. Entitlements come from stored allocation records and are independent of the customer-entered household size. Allocation and distribution operations are described in the [inventory and distribution guide](inventory-distribution.md). The entitlement view shows the current calendar month in India and exposes only the authenticated customer's card allocation.

## Populate the catalog

Import actual operator-approved shop details with the catalog command from the local Compose stack. It creates the district if needed and rejects an existing shop code. Supply your own values.

```powershell
docker compose exec api python -m app.core.catalog --district "District name" --code "Shop code" --name "Shop name" --locality "Locality" --address "Address" --working-hours "Listed hours"
```

A manual development API can run the same module through its Python environment. The government management interface is scheduled for a later phase.

## API and database

| Endpoint | Behavior |
| --- | --- |
| GET, PUT /api/v1/customer/profile | Read or save the authenticated customer's profile and home district. |
| GET, PUT /api/v1/customer/ration-card | Read a masked card, register a number, or update household size. |
| GET /api/v1/customer/districts | Return a search-filtered district page. |
| GET /api/v1/customer/shops | Return active shops with q, district_id, limit, and offset filters. |
| GET /api/v1/customer/shops/{shop_id} | Return the selected active shop's catalog record. |
| GET /api/v1/customer/entitlements | Return the authenticated customer's current-month allocation, distributed quantity, and remaining quantity. |

Migration 0002_customer adds customer_profiles, ration_cards, commodities and monthly_entitlements and extends ration_shops with catalog metadata. Profile and card records reference users. Monthly entitlements have a composite key of card, month, and commodity and use fixed-precision quantities. Constraints prevent duplicate cards and distribution quantities outside the allocation. Customer documents and entitlement responses use no-store caching, and only the owner may access them through these routes.

The development browser suite includes a simulated customer flow and an optional live PostgreSQL case. The live case expects FPS_E2E_CUSTOMER_FIXTURE to contain an isolated customer's email, password, masked card string, and catalog shop details. The fixture has one monthly entitlement with 16.875 kg remaining. The backend suite checks migration, role and record isolation, duplicate normalization, and search results.
## Official Tamil Nadu shop directory

The Find shops page includes 34,770 records across all 38 districts from the [BharatMaps DoFD PDS 2023 snapshot](https://bharatmaps.gov.in/BharatMapsMVC/Home/Map). The import uses the [archived Parquet file](https://github.com/ramSeraph/indian_facilities/releases/download/govt-services/Bharatmaps_DoFD_PDS_2023.parquet). Listings show the source year, shop code, district, and locality and taluk when provided. Confirm current shop details through [TNPDS](https://www.tnpds.gov.in/). SmartRation booking is available for managed shops.

To load the directory, migrate the target database to head, install DuckDB in the backend maintenance environment, and run from the backend directory with the target `DATABASE_URL`:

```text
python -m app.core.official_shop_import /path/to/Bharatmaps_DoFD_PDS_2023.parquet
```

The command validates the file checksum, maps historical district spellings to the current directory, and checks all 38 districts before committing. Rerunning the same snapshot preserves listing IDs and managed shops.

Directions use the archived BharatMaps points and display their 2023 vintage. The [Namakkal Assembly record](https://tnlasdigital.tn.gov.in/jspui/retrieve/896801#page=183) and [Tiruppur Assembly record](https://www.tnlasdigital.tn.gov.in/jspui/retrieve/939444#page=55) provide shop-code-matched area descriptions. For the SRV Nagar shop, the Assembly identifies it as full-time, so the app displays the published [Civil Supplies standard full-time hours](https://consumer.tn.gov.in/service_standards.htm). The directory leaves unverified shop-specific hours and street addresses blank.

**Use my location** requests browser permission on demand and ranks mapped shops by approximate straight-line distance. Search and district filters still apply. The browser rounds the location and sends it in the request body over HTTPS. The API uses it to answer that request and does not write it to the database. **Clear location** returns to the regular listing.

On a managed shop’s detail page, **Collection readiness** compares the customer’s remaining entitlement for the current IST month with the shop’s recorded stock. Unknown stock and insufficient stock have distinct labels. The check is advisory and does not reserve inventory.

For a commodity with insufficient or unknown stock, **Notify me when enough stock arrives** sets a one-time in-app alert for that shop and the current IST month. Customers can cancel it from Collection Readiness. When a stock increase reaches the customer’s remaining entitlement, the notification links back to the shop. Subscriptions expire at month end.

**My restock alerts** lists all of the signed-in customer's pending alerts for the current month, with shop and commodity details and a cancellation action. Find it in customer navigation or open it from Collection Readiness.

From this page, **Enable mobile push** asks the browser for permission and enrolls that browser for restock notifications. On iOS and iPadOS, open the app from the Home Screen. **Turn off mobile push** removes the device registration while keeping the in-app inbox. Push notifications point to the inbox and omit shop, item, and ration-card details from the lock screen.

From **My bookings**, **Add to calendar** downloads an iCalendar file for an upcoming booking. It contains the slot and shop name and omits ration card and QR credentials. Changes made after downloading need to be updated in the calendar app.
