"""Data-driven attribution and channel value for the Google Merchandise Store.

Data: Google Analytics 360 sample in BigQuery (`bigquery-public-data.google_analytics_sample`),
Aug 1 2016 - Aug 1 2017. SQL in sql/ builds every user's journey (sessions in time order up to the
first purchase) and returns aggregated inputs: channel-to-channel transition counts, channel-set
coalitions, single-touch credit and 180-day value by acquisition channel.

Models
  * Last click / first click: the defaults most reporting uses.
  * Markov chain (first order) removal effect: how much conversion probability drops when a
    channel is removed from every journey. Uncertainty from 1,000 Dirichlet draws of the
    transition matrix (Bayesian bootstrap of the observed counts).
  * Shapley value: each channel's average marginal contribution over all orderings of the
    8 channels (exact, 256 coalitions), with v(S) = conversions (or revenue) of journeys whose
    channel set is contained in S.
"""
import itertools
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
DATA, CHARTS = ROOT / "data", ROOT / "charts"
CHARTS.mkdir(exist_ok=True)
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
COLORS = {"Last click": "#9aa0a6", "Markov": "#1a73e8", "Shapley": "#34a853"}
rng = np.random.default_rng(7)

tr = pd.read_csv(DATA / "transitions.csv")
co = pd.read_csv(DATA / "coalitions.csv")
st = pd.read_csv(DATA / "single_touch.csv").set_index("channel")
lt = pd.read_csv(DATA / "ltv_by_first_channel.csv").set_index("first_channel")
lens = pd.read_csv(DATA / "journey_lengths.csv")

CH = sorted(set(tr.a) - {"(start)"})
STATES = ["(start)"] + CH + ["(conversion)", "(null)"]
idx = {s: i for i, s in enumerate(STATES)}
TOTAL_CONV = int(tr.loc[tr.b == "(conversion)", "n"].sum())
TOTAL_REV = float(co.revenue.sum())
JOURNEYS = int(tr.loc[tr.a == "(start)", "n"].sum())

counts = np.zeros((len(STATES), len(STATES)))
for r in tr.itertuples():
    counts[idx[r.a], idx[r.b]] += r.n
counts[idx["(conversion)"], idx["(conversion)"]] = 1
counts[idx["(null)"], idx["(null)"]] = 1


def p_conv(P, removed=None):
    """Probability of reaching (conversion) from (start); a removed channel sends traffic to (null)."""
    P = P.copy()
    if removed is not None:
        k = idx[removed]
        P[:, idx["(null)"]] += P[:, k]
        P[:, k] = 0
        P[k, :] = 0
        P[k, idx["(null)"]] = 1
    transient = [idx[s] for s in STATES if s not in ("(conversion)", "(null)")]
    Q = P[np.ix_(transient, transient)]
    R = P[np.ix_(transient, [idx["(conversion)"]])]
    absorb = np.linalg.solve(np.eye(len(transient)) - Q, R)
    return float(absorb[transient.index(idx["(start)"]), 0])


def removal_shares(P):
    base = p_conv(P)
    re = np.array([(base - p_conv(P, c)) / base for c in CH])
    return base, re / re.sum(), re


P = counts / counts.sum(1, keepdims=True)
base, markov_share, removal = removal_shares(P)

draws = []
for _ in range(1000):
    Pd = np.vstack([rng.dirichlet(row + 1e-9) if row.sum() else row for row in counts])
    draws.append(removal_shares(Pd)[1])
draws = np.array(draws)
markov_lo, markov_hi = np.percentile(draws, [2.5, 97.5], axis=0)

# ---------------- Shapley value (exact) ----------------
co["set"] = co.channel_set.str.split("|").apply(frozenset)
def shapley(col):
    v = {}
    for k in range(len(CH) + 1):
        for S in itertools.combinations(CH, k):
            S = frozenset(S)
            v[S] = co.loc[co.set.apply(lambda x: x <= S), col].sum()
    n = len(CH)
    phi = {}
    for c in CH:
        tot = 0.0
        others = [x for x in CH if x != c]
        for k in range(n):
            w = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
            for S in itertools.combinations(others, k):
                S = frozenset(S)
                tot += w * (v[S | {c}] - v[S])
        phi[c] = tot
    return pd.Series(phi)

shap_conv = shapley("conversions")
shap_rev = shapley("revenue")

# ---------------- comparison table ----------------
tab = pd.DataFrame(index=CH)
tab["last_click_conv"] = st.last_conv.reindex(CH).fillna(0)
tab["first_click_conv"] = st.first_conv.reindex(CH).fillna(0)
tab["markov_conv"] = markov_share * TOTAL_CONV
tab["markov_lo"] = markov_lo * TOTAL_CONV
tab["markov_hi"] = markov_hi * TOTAL_CONV
tab["shapley_conv"] = shap_conv
tab["last_click_rev"] = st.last_rev.reindex(CH).fillna(0)
tab["shapley_rev"] = shap_rev
tab["markov_vs_last_click"] = tab.markov_conv / tab.last_click_conv.replace(0, np.nan) - 1
tab["shapley_vs_last_click"] = tab.shapley_conv / tab.last_click_conv.replace(0, np.nan) - 1
tab = tab.sort_values("markov_conv", ascending=False)
tab.round(3).to_csv(ROOT / "attribution_comparison.csv")

# ---------------- channel value (180-day value per acquired user) ----------------
lt = lt[lt.users >= 1000].copy()
lt["value_per_user_180d"] = lt.rev_180d / lt.users
lt["buyer_rate"] = lt.buyers / lt.users
lt["repeat_rate"] = lt.repeat_buyers / lt.buyers.replace(0, np.nan)
lt["growth_30_to_180"] = lt.rev_180d / lt.rev_30d.replace(0, np.nan) - 1
lt["share_users"] = lt.users / lt.users.sum()
lt["share_value"] = lt.rev_180d / lt.rev_180d.sum()
lt = lt.sort_values("value_per_user_180d", ascending=False)
lt.round(4).to_csv(ROOT / "channel_value.csv")

multi = lens[lens.sessions_capped_8 >= 2]
res = {
    "journeys": JOURNEYS, "conversions": TOTAL_CONV, "revenue": round(TOTAL_REV, 2),
    "markov_baseline_conversion_prob": round(base, 5), "observed_conversion_rate": round(TOTAL_CONV / JOURNEYS, 5),
    "share_conversions_multi_session": round(float(multi.conversions.sum() / TOTAL_CONV), 4),
    "conv_rate_single_session": round(float(lens.conversions[0] / lens.users[0]), 4),
    "conv_rate_multi_session": round(float(multi.conversions.sum() / multi.users.sum()), 4),
    "attribution": tab.round(2).reset_index().rename(columns={"index": "channel"}).to_dict("records"),
    "channel_value": lt.round(4).reset_index().to_dict("records"),
}
json.dump(res, open(ROOT / "results.json", "w"), indent=1, default=float)

# ---------------- charts ----------------
show = [c for c in tab.index if c != "(Other)"]
x = np.arange(len(show)); w = 0.27
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.bar(x - w, tab.loc[show, "last_click_conv"], w, label="Last click", color=COLORS["Last click"])
ax.bar(x, tab.loc[show, "markov_conv"], w, label="Markov (data-driven)", color=COLORS["Markov"],
       yerr=[tab.loc[show, "markov_conv"] - tab.loc[show, "markov_lo"], tab.loc[show, "markov_hi"] - tab.loc[show, "markov_conv"]], capsize=2)
ax.bar(x + w, tab.loc[show, "shapley_conv"], w, label="Shapley", color=COLORS["Shapley"])
ax.set_xticks(x, show, rotation=15); ax.set_ylabel("Conversions credited")
ax.set_title("Who gets credit for 10,022 purchases? Last click vs data-driven attribution", loc="left")
ax.legend(frameon=False)
plt.tight_layout(); plt.savefig(CHARTS / "01_attribution_comparison.png"); plt.close()

fig, ax = plt.subplots(figsize=(8, 3.8))
d = tab.loc[show, "markov_vs_last_click"].sort_values()
ax.barh(d.index, d * 100, color=["#d93025" if v < 0 else "#1a73e8" for v in d])
for i, v in enumerate(d * 100):
    ax.text(v, i, f" {v:+.0f}%", va="center", fontsize=8, ha="left" if v >= 0 else "right")
ax.axvline(0, color="black", lw=0.8)
ax.set_xlabel("Markov credit vs last-click credit (%)")
ax.set_title("Channels last click under- and over-credits", loc="left")
plt.tight_layout(); plt.savefig(CHARTS / "02_credit_shift.png"); plt.close()

fig, ax = plt.subplots(figsize=(8, 3.8))
v = lt[["value_per_user_180d"]].iloc[::-1]
ax.barh(v.index, v.value_per_user_180d, color="#1a73e8")
for i, val in enumerate(v.value_per_user_180d):
    ax.text(val, i, f" ${val:.2f}", va="center", fontsize=8)
ax.set_xlabel("Revenue per acquired user in first 180 days ($)")
ax.set_title("What a new user is worth, by the channel that brought them", loc="left")
plt.tight_layout(); plt.savefig(CHARTS / "03_value_per_user.png"); plt.close()

fig, ax = plt.subplots(figsize=(8, 3.6))
lab = [str(k) if k < 8 else "8+" for k in lens.sessions_capped_8]
ax.bar(lab, lens.conversions / lens.users * 100, color="#1a73e8")
ax.set_xlabel("Sessions before purchase (or in total)"); ax.set_ylabel("Conversion rate (%)")
ax.set_title("Journeys with more sessions convert far more often", loc="left")
plt.tight_layout(); plt.savefig(CHARTS / "04_journey_length.png"); plt.close()

print(f"base p={base:.5f} observed={TOTAL_CONV/JOURNEYS:.5f}")
print(tab[["last_click_conv", "markov_conv", "markov_lo", "markov_hi", "shapley_conv", "markov_vs_last_click", "shapley_vs_last_click", "last_click_rev", "shapley_rev"]].round(2).to_string())
print(lt[["users", "buyers", "value_per_user_180d", "buyer_rate", "repeat_rate", "growth_30_to_180", "share_users", "share_value"]].round(4).to_string())
print({k: res[k] for k in ["share_conversions_multi_session", "conv_rate_single_session", "conv_rate_multi_session"]})
