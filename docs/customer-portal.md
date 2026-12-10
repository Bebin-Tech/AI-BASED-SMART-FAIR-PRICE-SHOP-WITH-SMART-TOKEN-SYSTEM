# Customer portal

Sign in as a customer to edit your profile, register a ration card, search active shops, and view your current-month allocations. Search accepts shop name, shop code, internal shop ID, district, locality, and address. Use the district filter to narrow an area. The list shows cataloged shops and their listed working hours.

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
