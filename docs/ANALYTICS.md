# Metric definitions

All calculations live in `backend/app/services/analytics.py`. Money is stored and returned
as integers in the currency's minor unit (cents).

## Periods

- A period is inclusive on both ends: presets are Today, Last 7 days, Last 30 days, This
  month, Last month, or a custom range of at most 731 days.
- The **comparison period** is the window of equal length that ends the day before the
  current period starts. For example, "Last month" (30 days in November) is compared with
  the preceding 30 days, not with the whole of October.
- Chart buckets are days, ISO weeks (starting Monday) or calendar months. Changing the
  granularity never changes totals (this is covered by a test).

## Revenue

| Metric | Definition |
|---|---|
| Gross revenue | Store and web sales (subscriptions + one-time purchases) + estimated ad earnings (AdMob, AppLovin MAX, LevelPlay) |
| Refunds | Amount refunded to customers in the period |
| Platform commissions | Store / payment processor fees, **net of fees returned on refunds** |
| Net revenue | Gross − refunds − commissions |
| Ad earnings | AdMob estimated earnings. These are already net of Google's share, so no further commission is applied |
| Revenue growth | (gross − previous gross) ÷ previous gross. The KPI's own change is shown in percentage points |

These identities are enforced by tests: sources sum to gross, applications sum to gross,
chart buckets sum to the totals, and gross − refunds − commissions = net.

Demo commission rates: App Store 15%, Google Play 15% (small-business programs), and Stripe
about 3.4% (2.9% + 30¢ per charge, approximated for daily batches).

### De-duplication

Every revenue record has a canonical `transaction_ref`, the store's own transaction ID, and
it must be unique per workspace (database constraint `uq_revenue_txn`). The ingestion service
(`services/ingestion.py`) is the only place that writes revenue. It skips any record whose ref
already exists, including duplicates within the same batch. Store-native providers are
ingested before aggregators, so App Store Connect's copy of a transaction takes precedence
over RevenueCat's copy of the same one. Each sync run records how many records it received,
how many it inserted, and how many duplicates it skipped. These counts appear on the
Integrations page.

## Subscriptions

| Metric | Definition |
|---|---|
| Active subscriptions | Active subscriptions at the end of the period, carried forward per app and store if a day is missing |
| New subscriptions / cancellations | Totals over the period |
| Churn rate (30-day) | Cancellations ÷ active subscriptions at the start of the period, scaled to 30 days |
| MRR | Monthly recurring revenue at the end of the period, net of store commission (App Store proceeds; Google Play after its fee) |
| ARR | MRR × 12 |
| ARPU (monthly) | Average MRR ÷ average active subscriptions (an annual plan counts a twelfth per month) |

## Advertising

| Metric | Definition |
|---|---|
| eCPM | Earnings ÷ impressions × 1,000 |
| CTR | Clicks ÷ impressions |

## Ad spend

| Metric | Definition |
|---|---|
| Ad spend | What Apple Ads, Google Ads, Meta Ads, manual entries and CSV imports report, converted at each day's rate |
| After ad spend | Net revenue − ad spend. **Not net profit:** taxes, salaries, servers and other costs are not included |
| Blended ROAS | Net revenue ÷ ad spend, over all revenue of the period, not only revenue attributed to ads |
| Cost per install | Ad spend ÷ installs reported by the ad platforms |

Spend is linked to an application through the campaign. DevPulse matches campaigns by store ID where the
platform reports it; the others stay "Not assigned" until you choose an app. A manual entry or CSV import for
the same campaign and days replaces the earlier one.

**Mediation.** AppLovin MAX and Unity LevelPlay report every network they mediate, AdMob included. While AdMob
is connected, its part is left out of the mediation figures, so the same money is counted once.

## Free plan

Limits are applied by the API, not only hidden in the interface: two applications (`FREE_APP_LIMIT`) and the
last 30 days (`FREE_HISTORY_DAYS`). Longer ranges answer 402. All data is still collected.

## Other

- **New customers:** first-time paying users reported by the stores (`daily_analytics.new_customers`).
- **Active providers:** only records from integrations in `demo` or `connected` status are
  counted. Disconnecting an integration removes its data from every report without deleting
  it.

## Demo data

`backend/app/demo/` generates about 430 days of deterministic data, ending today, for four
fictional apps: Save & Do, Vyntro, Pocket Ledger and Lumen Notes. Each has its own growth,
churn, weekly seasonality and pricing. A few scenarios are built in so the insights have
something real to detect:

- Save & Do cancellations rise over the last 30 days.
- Vyntro's eCPM falls over the last 3 weeks.
- Save & Do has a "featured" download spike about 74 days ago.
- RevenueCat re-reports the subscription batches for three of the apps, and all of those
  copies are de-duplicated.
