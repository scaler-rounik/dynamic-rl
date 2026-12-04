# Readiness: rl_uber@rehearsal

Checked 2026-12-03 16:47 against http://localhost:3112. Each process fired one real event, was read back through the clone's own API reads (GET, and POST endpoints named like reads), checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `take:eats_menu_items.is_available` | pass | 1 rows; POST /api/_p/api/getCatalogPresentationV2 shows it: .data.catalog[2].payload.standardItemsPayload.catalogItems[4].isAvailable: 'True' -> 'False' (+1 more) (row 3 of 3 tried) | - |
| `take:fares.capacity` | pass | 1 rows; POST /api/go/graphql (Products) shows it: .data.products.tiers[0].products[0].fares[0].capacity: '4' -> '3' (+1 more) | - |
| `take:ride_products.capacity` | **fail** | 1 rows written; none of 45 GET or POST-read endpoints read differs (on each of 5 rows tried) | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `take:ride_products.is_available` | pass | 1 rows; POST /api/go/graphql (Products) shows it: .data.products.tiers[1].products[3].isAvailable: 'True' -> 'False' (+1 more) | - |
| `cancel:trips.status` | pass | 1 rows; POST /api/graphql (Activities) shows it: .data.activities.upcoming.activities[0].description: '4 Dec, 12:00' -> '$9.25 · Canceled' | - |
| `drift:eats_catalog_items.price` | pass | 1 rows; POST /api/_p/api/getFeedV1 shows it: .data.feedItems[32].payload.items[12].catalogItem.price: '9400.0' -> '9328.1' (row 4 of 4 tried) | - |
| `drift:eats_customization_options.price` | **fail** | 1 rows written; none of 46 GET or POST-read endpoints read differs (on each of 5 rows tried) | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `drift:eats_menu_items.price` | pass | 1 rows; POST /api/_p/api/getCatalogPresentationV2 shows it: .data.catalog[3].payload.standardItemsPayload.catalogItems[4].itemThumbnailElements[0].payload.labelPayload.label.accessibilityText: '$5.99' -> '$5.90' (+1 more) (row 4 of 4 tried) | - |
| `drift:fares.fare` | pass | 1 rows; POST /api/go/graphql (Products) shows it: .data.products.tiers[2].products[0].fares[0].fare: '$9.24' -> '$8.83' (+1 more) | - |
| `expire:trips.phase_ends_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:eats_store_reviews` | pass | 1 rows; POST /api/_p/api/getStoreV1 shows it: .data.featuredReviews: 2 items -> 3 items | - |
| `drift:eats_order_items.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:fares.fare_amount_e5` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
