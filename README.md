# Data-Driven Attribution & Channel Value: Google Merchandise Store

**Question a CMO actually asks:** *which channels really drive sales, and what is a new customer from each channel worth?*
Most dashboards answer with last-click credit. This project rebuilds **714,167 real customer journeys** from
Google's Analytics 360 export in **BigQuery**, credits **10,022 purchases ($1.13M)** with two data-driven models
(Markov chain and Shapley value, the same family of methods behind Google Ads' data-driven attribution) and
measures **180-day value per acquired user** for 403,967 new users.

![Attribution comparison](charts/01_attribution_comparison.png)

## Executive summary

| Finding | Evidence |
|---|---|
| **Last click moves ~$50K and ~290 purchases to the wrong channels.** | Referral is over-credited by 293 purchases (-6%) and ~$49K; Direct (+6% to +14%) and Organic Search (+3%) are under-credited. Markov 95% intervals exclude last click for Referral and Direct. |
| **Half the revenue comes from journeys last click can't see.** | 52% of purchases follow 2+ sessions. Multi-session journeys convert at **5.7% vs 0.77%** for single-session visits (7.4x). |
| **Social brings 41% of new users but 0.2% of their value.** | 166K users acquired through Social produced $1.5K in 180 days ($0.009 per user), against **$10.26 per user from Referral** and $9.75 from Display. |
| **Display is small but high-value.** | 1,373 users, yet $9.75 per user and a 6.3% buyer rate, second only to Referral; data-driven models give it +11% to +18% more purchases than last click. |
| **Direct and Referral customers keep buying.** | 13% of their buyers buy again within 180 days; Direct revenue grows **59%** from day 30 to day 180, so 30-day ROAS understates it. |

## Recommendations

1. **Report on data-driven credit, not last click.** Set a Markov or Shapley model as the default view, with last click shown next to it for comparison. Budget decisions on Referral and Direct shift the most.
2. **Judge Social on value, not traffic.** It is the largest source of new users and the smallest source of value. Test it for awareness with a lift study before funding it for sales.
3. **Scale Display carefully with a holdout.** Per-user value is near the top, but the sample is small (1,373 users), so confirm the effect with a geo or user-level holdout before raising spend.
4. **Use a 180-day value window for Direct and Referral.** A 30-day window misses 27% to 37% of what these customers spend.
5. **Invest in return visits.** Remarketing and email capture move users from the 0.8% single-session conversion rate toward the 5.7% multi-session rate.

![Credit shift](charts/02_credit_shift.png)
![Value per user](charts/03_value_per_user.png)

## Results

**Attribution (conversions credited)**

| Channel | Last click | Markov (95% CI) | Shapley | Shapley revenue |
|---|---|---|---|---|
| Referral | 4,555 | 4,262 (4,180–4,357) | 4,251 | $470.8K |
| Organic Search | 3,113 | 3,209 (3,126–3,290) | 3,140 | $274.2K |
| Direct | 1,715 | 1,823 (1,752–1,889) | 1,955 | $333.5K |
| Paid Search | 418 | 429 (393–467) | 439 | $35.4K |
| Display | 113 | 125 (107–145) | 134 | $15.3K |
| Social | 98 | 123 (105–143) | 92 | $4.2K |
| Affiliates | 9 | 48 (42–54) | 10 | $0.7K |

Where the two data-driven models disagree (Social, Affiliates), the credit is uncertain and the
channel needs an experiment, not a model.

**180-day value by acquisition channel** (users first seen Aug 2016 – Jan 2017)

| Channel | New users | Buyer rate | Repeat rate | Value per user | Share of users | Share of value |
|---|---|---|---|---|---|---|
| Referral | 29,842 | 7.3% | 12.8% | $10.26 | 7.4% | 36.1% |
| Display | 1,373 | 6.3% | 10.3% | $9.75 | 0.3% | 1.6% |
| Direct | 52,424 | 2.1% | 13.1% | $6.10 | 13.0% | 37.7% |
| Paid Search | 8,677 | 3.0% | 8.1% | $3.24 | 2.1% | 3.3% |
| Organic Search | 139,469 | 1.2% | 6.4% | $1.29 | 34.5% | 21.1% |
| Social | 166,033 | 0.02% | 6.7% | $0.01 | 41.1% | 0.2% |

![Journey length](charts/04_journey_length.png)

## Method

1. **Journeys in BigQuery SQL** (`sql/01_journeys_attribution_inputs.sql`): sessions per `fullVisitorId` in time order, cut at the first transaction, with window functions; transition counts via `UNNEST(GENERATE_ARRAY(...))`; channel-set coalitions; first- and last-click credit. Only 35 MB scanned, so it runs in the free BigQuery sandbox.
2. **Markov chain** (`attribution.py`): absorbing-chain conversion probability from `(start)`; removal effect per channel; shares scaled to total purchases. Check: the model's conversion probability (1.403%) equals the observed rate. Uncertainty comes from 1,000 Dirichlet draws of each transition row.
3. **Shapley value:** exact over all 256 channel coalitions, for both purchases and revenue.
4. **Channel value** (`sql/02_ltv_by_acquisition_channel.sql`): each user's first-session channel and 30/90/180-day revenue; the cohort is limited to users first seen before Feb 1, 2017, so every user has a full 180 days.

**Data-quality checks:** all inputs reconcile (714,167 journeys and 10,022 purchases in every table; transition flows in = flows out for every channel; revenue totals match across tables).

**Limits:** no media cost data, so this is credit and value, not ROAS. Attribution models are correlational, so pair them with incrementality tests (see [geo-incrementality-test](https://github.com/thekushvyas/geo-incrementality-test)). Cross-device journeys are only joined when GA identified the same user.

```
sql/                        BigQuery SQL (journeys, transitions, coalitions, channel value)
data/                       query outputs (aggregated)
attribution.py              Markov + Shapley models, bootstrap, channel value, charts
attribution_comparison.csv  credit by channel and model
channel_value.csv           value per acquired user by channel
results.json
```

**Run:** `pip install pandas numpy matplotlib` then `python attribution.py` (about 2 seconds).
Data: `bigquery-public-data.google_analytics_sample` (Google Merchandise Store, Aug 2016 – Aug 2017).

*Built with AI assistance (Claude); every number is a real output of the SQL and code in this repo.*
