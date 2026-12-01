# Readiness: rl_charlesschwab

Checked 2026-12-01 19:47 against http://127.0.0.1:8105. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `expire:account_access_invitations.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:bond_bid_requests.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:check_request_details.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:option_quotes.expiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:option_quotes.expiration_type` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:orders.gtc_expiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_markets_network_airings.end_time` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_option_expirations.expiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_option_expirations.expiration_type` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_option_strategy_groups.first_expiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_option_strategy_groups.second_expiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:research_option_strategy_groups.expiration_type` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:secure_messages.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:assistant_turns` | **fail** | SqlError: (sqlite3.IntegrityError) UNIQUE constraint failed: assistant_turns.unique_id
[SQL: INSERT INTO "assistant_turns" ("id", "session_id", "intent_name", "query_text", "response", "unique_id", "usefulness", "usefulness_comment", "created_at") VALUES (7, 1, 'VIEW_ROUTING_NUMBERS', 'View routing  | The write itself failed; see evidence. Fix the process in overrides or disable it. |
| `arrival:investing_themes` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:ipo_offerings` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:legacy_companies_in_news` | **fail** | GET /api/research/securities answered 500; GET /api/research/security/MRP/growth-of-10k answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:legacy_holding_headlines` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:research_articles` | **fail** | SqlError: (sqlite3.IntegrityError) UNIQUE constraint failed: research_articles.doc_key
[SQL: INSERT INTO "research_articles" ("id", "security_id", "title", "source", "published_at", "body", "category", "doc_key", "product", "symbols", "legacy_only", "time_known") VALUES (2697, 862, 'Evercore ISI Adj | The write itself failed; see evidence. Fix the process in overrides or disable it. |
| `arrival:secure_messages` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:securities` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:transactions` | **fail** | GET /api/research/securities answered 500 | The change breaks an invariant; disable the process or correct its params in overrides. |
| `cancel:ipo_offerings.phase` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `drift:bond_offerings.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:bond_quotes.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:bond_trades.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:bond_trades.yield_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:bond_yield_cells.yield_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:cash_interest_rates.minimum_balance` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_etf_categories.ytd_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_etf_overview_tiles.return_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_fund_category_leaders.return_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_idea_etf_rows.ytd_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_idea_etf_rows.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_country_profiles.price_sales` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_country_profiles.price_cash_flow` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_country_profiles.price_book` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_country_profiles.return_on_equity_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_country_profiles.dividend_yield_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_cross_rates.rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_currencies.usd_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_currency_moves.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_holdings.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_holdings.exposure_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_holdings.index_weight_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_most_actives.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_intl_sector_weights.weight_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_market_etfs.change_1m_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_news_mentions.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_news_symbols.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_sector_performance.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_ser_charts.avg_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_ser_returns.return_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_ser_stock_returns.price_start` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_ser_stock_returns.price_end` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_ser_stock_returns.return_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_stock_list_rows.price_change_ytd` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_stock_list_rows.price_book` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:legacy_stock_list_rows.price_sales` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:muni_new_issue_securities.call_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:option_quotes.open_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:pcu_model_targets.percent` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:pcu_osh_positions.purchase_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:pcu_osh_positions.total_purchase_cost` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:pcu_osh_positions.percent` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:pcu_osh_positions.coupon_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:plan_colleges.total_costs` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:realized_lots.closing_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:realized_lots.cost_basis` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_calendar_events.amount` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_calendar_events.revenue_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_future_quotes.last_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_future_quotes.last_change_percent` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_index_rows.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_movers.price_last` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_movers.price_change` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_movers.price_change_percent` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_movers.price_low_52week` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_movers.price_high_52week` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_rating_changes.price_target` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_companies.price_book` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_companies.price_earnings_ttm` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_companies.price_sales_fy` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_companies.price_change_1day` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_companies.price_change_pct_1day` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_heatmap.change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_nodes.price_book` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_nodes.price_earnings_ttm` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_markets_sector_nodes.price_sales_fy` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_option_chains.underlying_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_option_strategy_feeds.underlying_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.iiv_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.iiv_change_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.total_net_assets` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.total_holdings` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.total_assets` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.regular_last_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:research_security_profiles.regular_percent_change` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_tools_fund_finder_funds.rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:research_tools_fund_finder_funds.transaction_fee` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:security_events.annual_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:security_events.beat_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `arrival:account_access_roles` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:account_alert_preferences` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:account_value_snapshots` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:ipo_cotps` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:ipo_questionnaires` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:paperless_preferences` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:positions` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:security_alert_rules` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:security_alerts` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:tax_lots` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:watchlist_items` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
