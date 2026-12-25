"""Builds notebooks/analysis.ipynb from the cells below, so the notebook stays
reviewable as plain Python. Run: python tools/build_notebook.py && jupyter nbconvert --execute ..."""
import nbformat as nbf

cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: cells.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Zippto Night Owl: does midnight delivery pay, and does free delivery build a habit?

This notebook runs the whole analysis end to end from the raw zip contents in `data/raw/`:

1. **M1 Data quality**: `sql/01_clean.sql`
2. **M2 Unit economics**: `sql/02_unit_economics.sql`
3. **M3 The 12 business questions**: `sql/03_business_questions.sql`
4. **M4 Experiment readout**: `sql/04_experiment.sql` + statistics below
5. **Bonus**: day-time halo of night users, 4-week night forecast
6. Exports the cleaned order-level table for the Streamlit dashboard

All times are **IST**. Night = 00:00-03:59 IST. Money is in Rs.
""")

code("""
import json, duckdb, numpy as np, pandas as pd
from scipy import stats
import matplotlib.pyplot as plt
from pathlib import Path

ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()
FIG = ROOT / 'report' / 'figures'; FIG.mkdir(parents=True, exist_ok=True)
OUT = ROOT / 'outputs'; OUT.mkdir(exist_ok=True)
DB = ROOT / 'zippto.duckdb'
if DB.exists(): DB.unlink()
con = duckdb.connect(str(DB))

import os, zipfile; os.chdir(ROOT)  # SQL files use paths relative to the repo root
RAW = ROOT / 'data' / 'raw'
if not (RAW / 'orders.csv').exists():  # the repo ships the original dataset zip; unpack it once
    with zipfile.ZipFile(RAW / 'zippto_night_owl_v1.zip') as z:
        for m in z.namelist():
            if m.endswith(('.csv', '.json')) and '/' not in m:
                z.extract(m, RAW)

def run_sql(path):
    \"\"\"Run every statement in a .sql file; return the result of the last SELECT.\"\"\"
    last = None
    for st in duckdb.extract_statements(open(path).read()):
        r = con.execute(st.query)
        if st.type.name == 'SELECT':
            last = r.df()
    return last

pd.set_option('display.width', 200); pd.set_option('display.max_columns', 30)
plt.rcParams.update({'figure.dpi': 120, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.alpha': .25, 'font.size': 9})
NIGHT, DAY, TREAT, CTRL = '#3b4cc0', '#bbbbbb', '#e8743b', '#3b4cc0'
""")

md("## M1 · Data quality")
code("""
dq = run_sql('sql/01_clean.sql')
dq.to_csv(OUT / 'm1_data_quality_log.csv', index=False)
dq
""")
code("""
# Proof that the legacy_pos timestamps are UTC: the same order_id appears in both systems,
# and after +5:30 the two timestamps match to the second in every one of these pairs.
con.sql('''
WITH pairs AS (
  SELECT order_id,
         max(created_ist) FILTER (WHERE source_system='app')        AS app_ts,
         max(created_ist) FILTER (WHERE source_system='legacy_pos') AS legacy_ts_as_ist
  FROM s4b GROUP BY 1 HAVING count(DISTINCT source_system) = 2)
SELECT count(*) AS cross_system_pairs,
       count(*) FILTER (WHERE app_ts = legacy_ts_as_ist) AS identical_after_conversion
FROM pairs''').df()
""")
code("""
# Why the time zone fix matters for a midnight window:
# share of orders that would be labelled "night" with and without the fix
con.sql('''
SELECT
  count(*) FILTER (WHERE hour(created_ist) < 4)                                                AS night_orders_fixed,
  count(*) FILTER (WHERE hour(CASE WHEN created_at LIKE '%Z'
                                   THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ')
                                   ELSE created_ist END) < 4)                                  AS night_orders_if_utc_read_as_ist
FROM s4c WHERE order_id NOT LIKE '%-R' AND status = 'DELIVERED' ''').df()
""")
code("""
# Refund rows carry the refund time, not the order time. Before launch (no night service)
# the raw file still shows "night" rows; every one of them is a refund row.
con.sql('''
SELECT status, count(*) AS rows_00_04_before_launch
FROM s4c WHERE hour(created_ist) < 4 AND created_ist < TIMESTAMP '2026-09-28'
GROUP BY 1''').df()
""")

md("""
## M2 · Unit economics

Contribution margin per delivered order =
**22% x (GMV - discount - refund) + delivery fee - rider cost (by hour) - Rs 7 packaging - night store cost**,
where the Rs 2,300 per night-enabled store per night is spread over that store-night's delivered orders.
""")
code("""
run_sql('sql/02_unit_economics.sql')
ue_band = con.sql('SELECT * FROM ue_by_band').df(); ue_band.to_csv(OUT/'m2_ue_by_band.csv', index=False)
ue_band
""")
code("""
ue_city = con.sql('SELECT * FROM ue_band_city').df(); ue_city.to_csv(OUT/'m2_ue_band_city.csv', index=False)
ue_city
""")
code("""
night_city = con.sql('''
SELECT city, count(*) AS night_orders,
       round(avg(net_revenue),1) AS net_rev, round(avg(rider_cost+packaging_cost),1) AS rider_pack,
       round(avg(contribution_margin + store_cost),1) AS cm_before_store_cost,
       round(avg(store_cost),1) AS store_cost, round(avg(contribution_margin),1) AS cm_per_order,
       round(sum(contribution_margin)/1e5,2) AS cm_8wk_lakh,
       round(count(*)/ (4*56.0),1) AS orders_per_store_night,
       round(2300/avg(contribution_margin + store_cost),1) AS breakeven_orders_per_store_night
FROM order_economics WHERE is_night GROUP BY 1 ORDER BY cm_per_order DESC''').df()
night_city.to_csv(OUT/'m2_night_by_city.csv', index=False); night_city
""")
code("""
night_city_grp = con.sql('''
SELECT city, experiment_group, count(*) AS orders, round(avg(delivery_fee),1) AS fee,
       round(avg(contribution_margin+store_cost),1) AS cm_before_store, round(avg(contribution_margin),1) AS cm_per_order
FROM order_economics WHERE is_night GROUP BY ALL ORDER BY 1,2''').df()
night_city_grp.to_csv(OUT/'m2_night_city_group.csv', index=False); night_city_grp
""")
code("""
# Sensitivity: if a refunded order loses the full refunded cash (goods not resold) instead of 22% of it
con.sql('''
SELECT is_night, round(avg(contribution_margin),1) AS cm_base,
       round(avg(contribution_margin - 0.78*refund_amount),1) AS cm_full_refund_loss
FROM order_economics GROUP BY 1''').df()
""")
code("""
# Waterfall chart: day vs night per order
b = con.sql('''SELECT is_night, avg(goods_margin) gm, avg(delivery_fee) fee, avg(rider_cost) rider,
               avg(packaging_cost) pack, avg(store_cost) store, avg(contribution_margin) cm
               FROM order_economics GROUP BY 1 ORDER BY 1''').df().set_index('is_night')
fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
for ax, (flag, title) in zip(axes, [(False, 'Day order (04-24)'), (True, 'Night order (00-04)')]):
    r = b.loc[flag]; steps = [('22% goods\\nmargin', r.gm), ('Delivery\\nfee', r.fee), ('Rider', -r.rider),
                              ('Packaging', -r.pack), ('Night\\nstore', -r.store)]
    cum = 0
    for i, (lab, v) in enumerate(steps):
        ax.bar(i, v, bottom=cum if v >= 0 else cum + v, color='#4c9a6a' if v >= 0 else '#c4553d', width=.6)
        cum += v
    ax.bar(len(steps), cum, color=NIGHT if flag else '#555', width=.6)
    ax.text(len(steps), cum + (3 if cum >= 0 else -9), f'Rs {cum:.0f}', ha='center', fontweight='bold')
    ax.axhline(0, color='k', lw=.8); ax.set_xticks(range(len(steps)+1), [s[0] for s in steps] + ['Contribution\\nmargin'])
    ax.set_title(title, loc='left', fontweight='bold')
axes[0].set_ylabel('Rs per delivered order')
plt.tight_layout(); plt.savefig(FIG/'m2_waterfall.png', bbox_inches='tight'); plt.show()
""")
code("""
fig, ax = plt.subplots(figsize=(7.5, 3.2))
s = con.sql('SELECT city, store_id, orders_per_night FROM ue_night_store ORDER BY orders_per_night').df()
cols = {'Bengaluru': '#3b4cc0', 'Mumbai': '#7b8fe0', 'Gurugram': '#e8743b', 'Hyderabad': '#f2b28f'}
ax.barh(s.store_id, s.orders_per_night, color=[cols[c] for c in s.city])
be = float(night_city.query("city=='Bengaluru'").breakeven_orders_per_store_night.iloc[0])
ax.axvline(2300/59.0, color='k', ls='--', lw=1); ax.text(2300/59.0 + .5, 1, 'break-even with\\nRs 25 fee (~39)', fontsize=8, va='center')
ax.set_xlabel('Delivered night orders per store-night (avg, 8 weeks)'); ax.set_title('Gurugram and Hyderabad night stores run at ~60% of break-even volume', loc='left', fontweight='bold')
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=v, label=k) for k, v in cols.items()], fontsize=7, loc='upper left', bbox_to_anchor=(1.01, 1))
plt.tight_layout(); plt.savefig(FIG/'m2_store_nights.png', bbox_inches='tight'); plt.show()
""")

md("### What would make a night store break even?")
code("""
# Per city: variable margin per night order at the Rs 25 fee (control-group orders), current orders per store-night,
# orders needed to cover Rs 2,300, and the extra margin per order that would be needed at today's volume.
be = con.sql('''
WITH v AS (SELECT city, avg(contribution_margin + store_cost) FILTER (WHERE experiment_group='control') AS var_cm_fee,
                  count(*) / (4*56.0) AS orders_per_store_night
           FROM order_economics WHERE is_night GROUP BY 1)
SELECT city, round(orders_per_store_night,1) AS orders_per_store_night, round(var_cm_fee,1) AS var_cm_with_fee,
       round(2300/var_cm_fee,1) AS breakeven_orders,
       round(greatest(0, 2300/orders_per_store_night - var_cm_fee),1) AS extra_rs_per_order_needed_today,
       round(2300/orders_per_store_night,1) AS store_cost_per_order_today
FROM v ORDER BY orders_per_store_night DESC''').df()
be.to_csv(OUT/'m2_breakeven_by_city.csv', index=False); be
""")

md("## M3 · The 12 business questions")
code("""
q = Path('sql/03_business_questions.sql')
answers = []
if q.exists():
    for st in duckdb.extract_statements(q.read_text()):
        r = con.execute(st.query)
        if st.type.name == 'SELECT':
            df = r.df(); answers.append(df); display(df)
""")

md("""
## M4 · Experiment readout: free night delivery vs control

* **Unit**: customer. 42,000 customers, all assigned on 2026-09-28 (launch night).
* **Treatment**: the Rs 25 night delivery fee is waived. Daytime fee (Rs 15) is unchanged in both arms.
* **Window**: 8 weeks after launch (2026-09-28 to 2026-11-22). Pre-period = the 8 weeks before.
* **Margin metric**: *variable* contribution margin (before the fixed night store cost), because the
  Rs 2,300 per store-night is paid whatever group a customer is in.
* Per-user metrics: Welch t-test, 95% CI. Ratio metrics (AOV, margin per order): delta method.
""")
code("""
run_sql('sql/04_experiment.sql')
u = con.sql('SELECT * FROM exp_users ORDER BY customer_id').df()
u['tenure_days'] = (pd.Timestamp('2026-09-28') - pd.to_datetime(u.signup_date)).dt.days
u['converted'] = (u.night_orders > 0).astype(int)
T, C = u[u.experiment_group == 'free_delivery'], u[u.experiment_group == 'control']

def diff_means(m, t=None, c=None, label=None):
    t = T if t is None else t; c = C if c is None else c
    a, b = t[m], c[m]; d = a.mean() - b.mean(); se = np.sqrt(a.var()/len(a) + b.var()/len(b))
    return dict(metric=label or m, free_delivery=a.mean(), control=b.mean(), diff=d,
                ci_low=d - 1.96*se, ci_high=d + 1.96*se, rel_lift=d / b.mean(), p_value=2*stats.norm.sf(abs(d/se)))

def diff_ratio(num, den, label):
    def r(df):
        x, y = df[num], df[den]; mx, my = x.mean(), y.mean(); R = mx / my
        v = (x.var()/mx**2 + y.var()/my**2 - 2*np.cov(x, y)[0, 1]/(mx*my)) * R**2 / len(df); return R, v
    (rt, vt), (rc, vc) = r(T), r(C); d = rt - rc; se = np.sqrt(vt + vc)
    return dict(metric=label, free_delivery=rt, control=rc, diff=d, ci_low=d - 1.96*se, ci_high=d + 1.96*se,
                rel_lift=d / rc, p_value=2*stats.norm.sf(abs(d/se)))
""")
md("### Randomisation checks")
code("""
srm = stats.chisquare([len(T), len(C)])
city_p = stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group))[1]
bal = pd.DataFrame([diff_means('pre_orders', label='Pre-period orders / user'),
                    diff_means('pre_gmv', label='Pre-period GMV / user'),
                    diff_means('tenure_days', label='Tenure at launch (days)')])
print(f'Sample ratio: {len(T):,} free_delivery vs {len(C):,} control -> chi2 p = {srm.pvalue:.3f}')
print(f'City mix: chi2 p = {city_p:.3f}')
bal.round(4)
""")
code("""
# Tenure is slightly unbalanced (p < 0.01, a gap of a few days). It does not predict the outcome
# much, but to be safe re-estimate the main effects with a regression that controls for it.
import statsmodels.formula.api as smf
u['treat'] = (u.experiment_group == 'free_delivery').astype(int)
adj = []
for m in ['night_orders', 'night_var_cm', 'post_var_cm', 'day_orders']:
    f = smf.ols(f'{m} ~ treat + tenure_days + pre_orders + city', data=u).fit(cov_type='HC1')
    lo, hi = f.conf_int().loc['treat']
    adj.append(dict(metric=m, adjusted_effect=f.params['treat'], ci_low=lo, ci_high=hi, p_value=f.pvalues['treat']))
pd.DataFrame(adj).round(4)
""")
md("### Effects")
code("""
res = pd.DataFrame([
    diff_means('converted', label='Night conversion (% of users with >=1 night order)'),
    diff_means('night_orders', label='Night orders per user (8 wks)'),
    diff_means('night_orders', T[T.converted == 1], C[C.converted == 1], 'Night orders per night buyer'),
    diff_ratio('night_gmv', 'night_orders', 'Night AOV (Rs)'),
    diff_ratio('night_var_cm', 'night_orders', 'Night variable margin per order (Rs)'),
    diff_means('night_var_cm', label='Night variable margin per user (Rs, 8 wks)'),
    diff_means('day_orders', label='Day orders per user (8 wks)'),
    diff_means('post_var_cm', label='Total variable margin per user (Rs, 8 wks, day+night)'),
])
res.to_csv(OUT/'m4_experiment_results.csv', index=False)
res.round(4)
""")
md("### Novelty check: lift in night orders per user, week by week")
code("""
w = con.sql('''
SELECT e.customer_id, e.experiment_group, wk.week_start, count(o.order_id) AS n
FROM experiment e
CROSS JOIN (SELECT DISTINCT week_start FROM order_economics WHERE week_start >= DATE '2026-09-28') wk
LEFT JOIN order_economics o ON o.customer_id = e.customer_id AND o.week_start = wk.week_start AND o.is_night
GROUP BY ALL''').df()
rows = []
for i, (wk, g) in enumerate(w.groupby('week_start'), 1):
    a, b = g[g.experiment_group == 'free_delivery'].n, g[g.experiment_group == 'control'].n
    d = a.mean() - b.mean(); se = np.sqrt(a.var()/len(a) + b.var()/len(b))
    rows.append(dict(week=i, week_start=wk.date(), free_delivery=a.mean(), control=b.mean(),
                     lift=d/b.mean(), ci_low=(d-1.96*se)/b.mean(), ci_high=(d+1.96*se)/b.mean(), p_value=2*stats.norm.sf(abs(d/se))))
nov = pd.DataFrame(rows); nov.to_csv(OUT/'m4_novelty_weekly.csv', index=False)
slope = stats.linregress(nov.week, nov.lift)
print(f'Lift falls by {-slope.slope*100:.1f} pts per week (p = {slope.pvalue:.4f})')
nov.round(4)
""")
code("""
fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.2))
ax = axes[0]
ax.plot(nov.week, nov.free_delivery, marker='o', color=TREAT, label='Free delivery')
ax.plot(nov.week, nov.control, marker='o', color=CTRL, label='Control (Rs 25 fee)')
ax.set_title('Night orders per user per week', loc='left', fontweight='bold'); ax.set_xlabel('Week since launch'); ax.legend(fontsize=8)
ax = axes[1]
ax.errorbar(nov.week, nov.lift*100, yerr=[(nov.lift-nov.ci_low)*100, (nov.ci_high-nov.lift)*100], fmt='o', color=TREAT, capsize=3)
ax.axhline(0, color='k', lw=.8); ax.set_title('Lift from free delivery (95% CI)', loc='left', fontweight='bold')
ax.set_xlabel('Week since launch'); ax.set_ylabel('% lift')
plt.tight_layout(); plt.savefig(FIG/'m4_novelty.png', bbox_inches='tight'); plt.show()
""")

md("### Robustness: bootstrap CIs, effect by city, minimum detectable effect")
code("""
rng = np.random.default_rng(42)
def boot(metric, B=2000):
    a, b = T[metric].to_numpy(), C[metric].to_numpy()
    d = [rng.choice(a, a.size).mean() - rng.choice(b, b.size).mean() for _ in range(B)]
    return np.percentile(d, [2.5, 97.5])
rows = []
for m in ['converted', 'night_orders', 'night_var_cm', 'post_var_cm']:
    lo, hi = boot(m); rows.append(dict(metric=m, diff=T[m].mean()-C[m].mean(), boot_ci_low=lo, boot_ci_high=hi))
bs = pd.DataFrame(rows); bs.to_csv(OUT/'m4_bootstrap.csv', index=False); bs.round(4)
""")
code("""
# Heterogeneity: does the waiver work better in any city?
het = []
for city, g in u.groupby('city'):
    t, c = g[g.treat == 1], g[g.treat == 0]
    for m in ['night_orders', 'night_var_cm', 'post_var_cm']:
        dd = t[m].mean() - c[m].mean(); se = np.sqrt(t[m].var()/len(t) + c[m].var()/len(c))
        het.append(dict(city=city, metric=m, control=c[m].mean(), diff=dd, ci_low=dd-1.96*se, ci_high=dd+1.96*se,
                        rel=dd/c[m].mean(), p_value=2*stats.norm.sf(abs(dd/se))))
het = pd.DataFrame(het); het.to_csv(OUT/'m4_by_city.csv', index=False)
het.round(3)
""")
code("""
# Power: smallest conversion change this test could detect (80% power, 5% two-sided)
p0 = C.converted.mean(); n1, n2 = len(T), len(C)
mde = (1.96 + 0.84) * np.sqrt(p0*(1-p0)*(1/n1 + 1/n2))
print(f'Conversion MDE = {mde*100:.2f} pts ({mde/p0:.1%} relative). Observed {(T.converted.mean()-p0)*100:+.2f} pts.')
""")

md("""
## Bonus 1 · Do night users order more during the day too?

Naive comparison is biased (heavier customers are more likely to try nights), so compare
night buyers with non-night buyers **who had the same number of orders in the 8 weeks before launch**,
and use the randomised experiment as a cleaner test (did the group pushed towards nights order more by day?).
""")
code("""
u['night_user'] = u.night_orders > 0
u['pre_bucket'] = u.pre_orders.clip(upper=10)
halo = u.groupby(['pre_bucket', 'night_user']).day_orders.mean().unstack()
halo.columns = ['non_night_users', 'night_users']; halo['diff'] = halo.night_users - halo.non_night_users
wts = u[u.night_user].pre_bucket.value_counts(normalize=True).sort_index()
print(f'Matched difference in post-launch DAY orders per user (night users - others): {(halo["diff"]*wts).sum():+.3f}')
print(f"Pre->post change in day orders: night users {u[u.night_user].day_orders.mean()-u[u.night_user].pre_orders.mean():+.3f}, others {u[~u.night_user].day_orders.mean()-u[~u.night_user].pre_orders.mean():+.3f}")
halo.round(3)
""")

code("""
# Weekly day orders per customer: night buyers vs other customers re-weighted to the night buyers' pre-launch order mix
wd = con.sql('SELECT customer_id, week_start, count(*) AS day_orders FROM order_economics WHERE NOT is_night GROUP BY ALL').df()
grid = pd.MultiIndex.from_product([u.customer_id, sorted(wd.week_start.unique())], names=['customer_id', 'week_start']).to_frame(index=False)
wd = grid.merge(wd, how='left').fillna({'day_orders': 0}).merge(u[['customer_id', 'night_user', 'pre_bucket']])
ratio_w = u[u.night_user].pre_bucket.value_counts(normalize=True) / u[~u.night_user].pre_bucket.value_counts(normalize=True)
wd['w'] = np.where(wd.night_user, 1.0, wd.pre_bucket.map(ratio_w))
wd['wx'] = wd.w * wd.day_orders
agg = wd.groupby(['week_start', 'night_user'])[['wx', 'w']].sum()
wk_halo = (agg.wx / agg.w).unstack(); wk_halo.columns = ['other_customers_matched', 'night_buyers']
wk_halo.to_csv(OUT/'bonus_halo_weekly.csv')
fig, ax = plt.subplots(figsize=(8, 2.8))
ax.plot(wk_halo.index, wk_halo.night_buyers, marker='o', color=NIGHT, label='Customers who ordered at night')
ax.plot(wk_halo.index, wk_halo.other_customers_matched, marker='o', color='#999', label='Other customers (matched on pre-launch orders)')
ax.axvline(pd.Timestamp('2026-09-28'), color='k', ls=':', lw=1); ax.set_ylim(0, 0.55); ax.set_ylabel('day orders per customer')
ax.set_title('Day orders per customer per week: no lift for night buyers after launch (dotted line)', loc='left', fontweight='bold')
ax.legend(fontsize=7, loc='lower left')
plt.tight_layout(); plt.savefig(FIG/'bonus_halo.png', bbox_inches='tight'); plt.show()
wk_halo.round(3)
""")

md("## Bonus 2 · 4-week night demand forecast")
code("""
d = con.sql('''SELECT order_date, count(*) AS night_orders,
                      count(*) FILTER (WHERE experiment_group='control') AS ctrl,
                      count(*) FILTER (WHERE experiment_group='free_delivery') AS trt
               FROM order_economics WHERE is_night GROUP BY 1 ORDER BY 1''').df()
d['t'] = range(len(d)); d['dow'] = pd.to_datetime(d.order_date).dt.day_name()
from statsmodels.stats.anova import anova_lm
print('Day-of-week effect test p =', round(anova_lm(smf.ols('night_orders ~ t', data=d).fit(), smf.ols('night_orders ~ dow + t', data=d).fit())['Pr(>F)'].iloc[1], 3))
# Control arm is stable (no novelty); treatment arm decays toward it. Model each arm on weeks 3-8
fit = d[d.t >= 14]
h = np.arange(len(d), len(d) + 28)
fc = {}
for arm in ['ctrl', 'trt']:
    m = smf.ols(f'{arm} ~ t', data=fit).fit()
    fc[arm] = m.predict(pd.DataFrame({'t': h})); fc[arm + '_sd'] = np.sqrt(m.scale)
# Scenario A: keep waiver -> treatment arm continues its (decaying) trend but not below control
ratio = len(T) / len(C)
a_trt = np.maximum(fc['trt'], fc['ctrl'] * ratio)
scen_a = fc['ctrl'] + a_trt
# Scenario B: end waiver -> treatment arm behaves like control (scaled by group size)
scen_b = fc['ctrl'] * (1 + ratio)
sd = np.sqrt(fc['ctrl_sd']**2 + fc['trt_sd']**2)
fdays = pd.date_range(pd.to_datetime(d.order_date.max()) + pd.Timedelta(days=1), periods=28)
fcast = pd.DataFrame({'date': fdays, 'keep_waiver': scen_a, 'end_waiver': scen_b,
                      'lo80': scen_a - 1.28*sd, 'hi80': scen_a + 1.28*sd})
fcast['week'] = (np.arange(28) // 7) + 1
wk = fcast.groupby('week').agg(week_start=('date', 'min'), keep_waiver=('keep_waiver', 'sum'), end_waiver=('end_waiver', 'sum'))
wk[['keep_waiver', 'end_waiver']] = wk[['keep_waiver', 'end_waiver']].round(0)
# weekly 80% interval: daily sd * sqrt(7)
wk['lo80'] = (wk.keep_waiver - 1.28*sd*np.sqrt(7)).round(0); wk['hi80'] = (wk.keep_waiver + 1.28*sd*np.sqrt(7)).round(0)
wk.to_csv(OUT/'bonus_forecast_weekly.csv'); wk
""")
code("""
fig, ax = plt.subplots(figsize=(8, 3))
ax.plot(pd.to_datetime(d.order_date), d.night_orders, color=NIGHT, lw=1, label='Actual delivered night orders')
ax.plot(fcast.date, fcast.keep_waiver, color=TREAT, label='Forecast: keep free delivery')
ax.fill_between(fcast.date, fcast.lo80, fcast.hi80, color=TREAT, alpha=.15, label='80% interval')
ax.plot(fcast.date, fcast.end_waiver, color='k', ls='--', label='Forecast: end free delivery')
ax.set_title('Night orders per day: 8 weeks actual, 4 weeks forecast', loc='left', fontweight='bold'); ax.legend(fontsize=7, ncol=2)
plt.tight_layout(); plt.savefig(FIG/'bonus_forecast.png', bbox_inches='tight'); plt.show()
""")

code("""
# Backtest: fit the same method on weeks 3-6, forecast weeks 7-8, compare with what actually happened
tr, te = d[(d.t >= 14) & (d.t < 42)], d[d.t >= 42]
pc = smf.ols('ctrl ~ t', data=tr).fit().predict(te); pt = smf.ols('trt ~ t', data=tr).fit().predict(te)
pred = pc + np.maximum(pt, pc * ratio)
mape = (abs(pred - te.night_orders) / te.night_orders).mean()
tot_err = (pred.sum() - te.night_orders.sum()) / te.night_orders.sum()
naive = (abs(tr.night_orders.tail(7).mean() - te.night_orders) / te.night_orders).mean()
inside = ((te.night_orders >= pred - 1.28*sd) & (te.night_orders <= pred + 1.28*sd)).mean()
print(f'Backtest weeks 7-8: daily MAPE {mape:.1%} (naive last-week average: {naive:.1%}); 2-week total error {tot_err:+.1%}; {inside:.0%} of days inside the 80% interval')
pd.DataFrame([dict(daily_mape=mape, naive_daily_mape=naive, two_week_total_error=tot_err, share_days_in_80pct_interval=inside)]).to_csv(OUT/'bonus_forecast_backtest.csv', index=False)
""")

md("## Export for the dashboard")
code("""
cols = ['order_id','customer_id','store_id','city','created_ist','order_date','week_start','order_hour','hour_band','is_night',
        'experiment_group','gmv','discount','refund_amount','delivery_fee','net_revenue','rider_cost','packaging_cost','store_cost',
        'contribution_margin','promised_minutes','delivered_minutes','is_refunded','promo_code']
dash = con.sql(f"SELECT {', '.join(cols)} FROM order_economics").df()
(ROOT/'dashboard'/'data').mkdir(exist_ok=True)
dash.to_parquet(ROOT/'dashboard'/'data'/'orders_clean.parquet', index=False)
con.sql("SELECT * FROM orders_clean WHERE status='CANCELLED'").df()[['order_id','city','week_start','hour_band','experiment_group']] \\
   .to_parquet(ROOT/'dashboard'/'data'/'cancelled.parquet', index=False)
con.sql("SELECT e.customer_id, e.experiment_group, c.city FROM experiment e JOIN customers c USING (customer_id)").df() \
   .to_parquet(ROOT/'dashboard'/'data'/'users.parquet', index=False)
import shutil
for f in ['m1_data_quality_log.csv', 'bonus_forecast_weekly.csv', 'bonus_halo_weekly.csv', 'bonus_forecast_backtest.csv',
          'm4_novelty_weekly.csv', 'm4_experiment_results.csv', 'm4_by_city.csv', 'm2_breakeven_by_city.csv']:
    shutil.copy(OUT/f, ROOT/'dashboard'/'data'/f)
d[['order_date', 'night_orders']].to_csv(ROOT/'dashboard'/'data'/'night_daily.csv', index=False)
fcast.to_csv(ROOT/'dashboard'/'data'/'forecast_daily.csv', index=False)
print(len(dash), 'delivered orders exported')
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}})
nbf.write(nb, 'notebooks/analysis.ipynb')
print('wrote notebooks/analysis.ipynb with', len(cells), 'cells')
