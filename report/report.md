# Zippto Night Owl: do midnight deliveries pay?

Round 2 report · 340,249 raw order rows, 3 Aug to 22 Nov 2026 (16 weeks, nights launched 28 Sep) · times in IST, money in ₹
Code and data: `sql/`, `notebooks/analysis.ipynb` · Dashboard: link on the submission form

<div class="memo" markdown="1">

## CFO memo

**Re:** Night delivery (00:00–04:00) and the free-delivery test, first 8 weeks

**Decision.** Keep nights, but change how we run them.

1. End the free night delivery now.
2. Keep nights in Bengaluru and Mumbai, with the ₹25 fee.
3. Pause nights in Gurugram and Hyderabad, or try 2 night stores per city instead of 4 for a month and close any store that stays under 39 orders a night.

That takes nights from losing about ₹89k a week to making about ₹9k a week, roughly ₹51 lakh a year better. We don't lose volume by dropping the waiver.

**1. Nights lose money because of the store cost, and the waiver makes it worse.** A night order brings in ₹111 and costs ₹65 in rider and packaging, so it clears ₹46. The ₹2,300 we pay per store per night adds ₹70 an order and leaves us at −₹24 an order, or −₹7.15 lakh over 8 weeks. With the fee, a store breaks even at about 39 orders a night. Bengaluru (45) and Mumbai (40) get there, and their fee-paying orders already make money (+₹7.6 and +₹1.3). Gurugram and Hyderabad do 23 and lose ₹54 an order.

**2. Free delivery bought extra orders for a few weeks, then stopped.** Customers with free delivery ordered 15% more at night, but no extra customers started ordering at night (21.5% vs 21.2%, p = 0.38) and baskets stayed the same size. The lift went from 37% in week 1 to zero by week 8. Over the 8 weeks it cost ₹12.7 per customer in night margin and ₹7.75 per customer overall (95% CI ₹1.6 to ₹13.9).

**3. Night ordering doesn't spill over into the day.** The free-delivery group didn't order more by day (+1%, p = 0.28), and night customers order the same by day as similar customers who never ordered at night. Night orders are extra business, not a gateway to more daytime spend.

**Risks.** Eight weeks is too short to rule out a slow habit, so if Growth wants to keep testing, try a cheaper offer such as the first 3 night orders free. Pausing two cities may cost goodwill, and fewer stores means longer rides that could hurt the 15-minute promise (80% on time today). Bengaluru and Mumbai are only just over break-even, so a 10% drop in volume would push them back under; review monthly. Finally, if part of the ₹2,300 can be avoided, every city looks better than this.

</div>

## M1 · Data quality

| # | Issue | Rows affected | Rows after | Fix |
|---|---|---:|---:|---|
| 0 | Raw file | – | 340,249 | – |
| 1 | Test orders (`is_test = True`, customer `C_TEST_QA`, GMV ₹1) | 917 | 339,332 | Removed |
| 2 | 13 spellings for 4 cities (Bombay, BLR, Bangalore, Gurgaon, Hyd, lower case, trailing spaces) | 102,084 | 339,332 | Mapped to the 4 cities; matches the store's city on every row |
| 3 | Mixed time zones: `legacy_pos` is UTC (ends in `Z`), the app is IST | 101,970 | 339,332 | Added 5:30 to legacy rows |
| 4 | Exact duplicate rows | 1,127 | 338,205 | Dropped |
| 5 | Same order and system, only the city spelling differs | 1,015 | 337,190 | Kept one |
| 6 | Same order logged by both app and legacy_pos | 1,543 | 335,647 | Kept the app copy |
| 7 | Refunds as separate negative rows (`<order>-R`), stamped at refund time | 10,005 | 325,642 | Attached to the original order |
| 8 | Cancelled orders | 8,661 | 316,981 delivered | Left out of GMV, AOV and margin |

**Time zones matter here because the window starts at midnight.** A legacy order placed at 00:30 IST reads as 19:00 the evening before if you treat it as IST. Without the fix you'd count 27,289 night orders instead of 29,343. I checked that legacy really is UTC: the 1,543 orders logged in both systems match to the second once 5:30 is added.

**The cleaning decision I'd defend: refunds follow the order.** A refund row carries the time of the refund, not the order. Before nights launched, the raw file still had 1,461 rows between midnight and 4 AM, and every one was a refund. Grouping refunds by their own timestamp would put losses into hours where nothing was sold. So I joined every refund (all 10,005 matched) back to its order. Refunds are partial, 60% of the order on average.

Other checks found nothing: no discount above GMV, no order before signup, store, rider and customer cities always agree, no night orders at stores without night service, no order refunded twice.

## M2 · Unit economics

**Contribution margin = 22% × (GMV − discount − refund) + delivery fee − rider cost for that hour − ₹7 packaging − night store cost.** The store cost is ₹2,300 for each of the 16 night stores for each of the 56 nights since launch (₹20.6 lakh), split across that store-night's delivered orders. I assume cancelled orders cost nothing.

| Hour band | Orders | GMV / order | 22% goods margin | Fee | Net revenue | Rider | Pack | Night store | **Margin / order** | Total (₹ L) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Night 00–04** | 29,343 | 475 | 99.3 | 11.6 | 110.9 | 58 | 7 | 70.2 | **−24.4** | **−7.15** |
| Early 04–08 | 8,665 | 576 | 122.0 | 15.0 | 137.0 | 34 | 7 | 0 | 96.0 | 8.32 |
| Morning 08–12 | 52,260 | 575 | 121.6 | 15.0 | 136.6 | 34 | 7 | 0 | 95.6 | 49.95 |
| Afternoon 12–16 | 60,758 | 579 | 122.4 | 15.0 | 137.4 | 34 | 7 | 0 | 96.4 | 58.57 |
| Evening 16–20 | 87,405 | 575 | 121.7 | 15.0 | 136.7 | 34 | 7 | 0 | 95.7 | 83.61 |
| Late 20–24 | 78,550 | 576 | 121.8 | 15.0 | 136.8 | 37 | 7 | 0 | 92.8 | 72.90 |

Day bands cover all 16 weeks. Since launch only, a day order makes ₹94.88 (Q6).

![Waterfall](figures/m2_waterfall.png)

**Margin per order by hour band and city (₹)**

| Hour band | Bengaluru | Gurugram | Hyderabad | Mumbai |
|---|---:|---:|---:|---:|
| **Night 00–04** | **−4.7** | **−53.5** | **−54.7** | **−12.3** |
| Early 04–08 | 97.8 | 94.8 | 96.8 | 94.4 |
| Morning 08–12 | 95.1 | 96.5 | 94.7 | 96.1 |
| Afternoon 12–16 | 96.8 | 96.6 | 95.9 | 96.1 |
| Evening 16–20 | 95.4 | 96.2 | 95.5 | 95.6 |
| Late 20–24 | 92.4 | 93.4 | 93.0 | 92.8 |

**Are night orders margin-positive? Not today: −₹24 an order.** The problem is volume, not the order itself.

* Before the store cost, a night order makes ₹59 with the fee and ₹34 without it.
* So a store needs about 2,300 ÷ 59 ≈ 39 orders a night. Bengaluru stores average 45, Mumbai 40, Gurugram and Hyderabad 23.
* Fee-paying night orders already make money in Bengaluru (+₹7.6) and Mumbai (+₹1.3), and lose ₹40 in Gurugram and Hyderabad.
* Night baskets are smaller (₹475 vs ₹575) and riders cost more (₹58 vs ₹34), so before the store cost a night order earns about half a day order (₹46 vs ₹95).
* If a refund lost the full refunded amount instead of 22% of it, night margin would be −₹34 and day ₹87. Same conclusion.

![Store nights](figures/m2_store_nights.png)

**What it would take to break even** (margin measured on fee-paying orders)

| City | Orders / store-night | Margin / order before store cost | Break-even orders | Extra ₹ / order needed today |
|---|---:|---:|---:|---:|
| Bengaluru | 45.0 | ₹58.8 | 39.1 | – |
| Mumbai | 40.1 | ₹59.0 | 39.0 | – |
| Gurugram | 23.4 | ₹58.1 | 39.6 | ₹40.3 |
| Hyderabad | 22.6 | ₹61.1 | 37.6 | ₹40.7 |

Gurugram and Hyderabad would need a night fee of about ₹65. That would kill demand, so the lever is fewer stores, not price.

## M3 · The 12 business questions

Cleaned, delivered orders; night = 00:00–03:59 IST; since launch = from 28 Sep 2026, 00:00 IST. Each query is in `sql/03_business_questions.sql` under its Q number.

| # | Question | Answer | How |
|---|---|---|---|
| Q1 | Delivered orders after cleaning | **316,981** | count of cleaned delivered orders |
| Q2 | Net GMV by city since launch, ranked | **Bengaluru ₹3.21 Cr, Mumbai ₹2.92 Cr, Gurugram ₹1.70 Cr, Hyderabad ₹1.68 Cr** | `sum(gmv − refund_amount)`, ranked |
| Q3 | Night share of orders since launch | **16.89%** (29,343 of 173,726) | night ÷ all |
| Q4 | AOV since launch | **Night ₹475.08, day ₹575.30** | `avg(gmv)` |
| Q5 | On-time % since launch | **Night 80.31%, day 66.58%** | delivered within promised minutes |
| Q6 | Margin per order since launch | **Night −₹24.36, day ₹94.88** | formula above, with the full ₹20.6 L store cost (every store-night had orders) |
| Q7 | Most negative margin per night order | **Hyderabad, −₹54.67** (Gurugram −₹53.49, Mumbai −₹12.34, Bengaluru −₹4.69) | city margin minus city store cost, ÷ night orders |
| Q8 | Night repeat rate | **85.72%** (7,687 of 8,968 night customers ordered 2+ times) | |
| Q9 | Refund rate since launch | **Night 2.72%, day 1.81%** | refunds counted at the order's time; by refund time it would read 3.71% / 1.66%, which is wrong |
| Q10 | Duplicate rows removed | **3,685** (1,127 exact, 1,015 spelling-only, 1,543 cross-system); 3,702 if you include duplicates among the test orders | `dq_log` steps 4–6 |
| Q11 | Raw rows in UTC | **102,224** (all `legacy_pos`) | `created_at LIKE '%Z'` |
| Q12 | Night orders per assigned user, and lift | **Free delivery 0.7467, control 0.6501, +14.85%** | night orders ÷ all assigned users |

## M4 · Free-delivery experiment

42,000 customers were split on launch night: 21,098 got free night delivery (the ₹25 fee waived) and 20,902 kept the fee. The daytime fee was ₹15 for both. I compare all assigned customers over the 8 weeks after launch, whether they ordered or not. Per-customer metrics use Welch t-tests; AOV and margin per order use the delta method. Margin here is before the store cost, because that cost doesn't depend on which group a customer is in.

**Was the split fair?** Mostly yes.

| Check | Result |
|---|---|
| Group sizes | 21,098 vs 20,902, p = 0.34 |
| City mix | p = 0.49 |
| Orders per customer before launch | 3.408 vs 3.414, p = 0.83 |
| Spend per customer before launch | ₹1,962 vs ₹1,973, p = 0.53 |
| Tenure at launch | 253.6 vs 256.6 days, p = 0.009 |

The tenure gap is 3 days. Controlling for tenure, past orders and city gives the same results (total margin −₹7.42 per customer, p = 0.004).

**Results over 8 weeks, per assigned customer**

| Metric | Free delivery | Control | Difference (95% CI) | Lift | p |
|---|---:|---:|---|---:|---:|
| Conversion (any night order) | 21.5% | 21.2% | +0.35 pt (−0.43 to +1.14) | +1.7% | 0.38 |
| Night orders | 0.747 | 0.650 | +0.097 (+0.067 to +0.126) | **+14.9%** | <0.001 |
| Night orders per night buyer | 3.47 | 3.07 | +0.40 (+0.33 to +0.47) | +13.0% | <0.001 |
| Night AOV | ₹475.5 | ₹474.5 | +₹1.0 (−4.2 to +6.2) | +0.2% | 0.71 |
| Night margin per order | ₹34.4 | ₹59.1 | −₹24.7 (−25.9 to −23.5) | −41.8% | <0.001 |
| Night margin per customer | ₹25.7 | ₹38.4 | −₹12.7 (−14.3 to −11.1) | **−33.1%** | <0.001 |
| Day orders | 3.454 | 3.421 | +0.033 (−0.026 to +0.091) | +1.0% | 0.28 |
| **Total margin per customer** | ₹354.4 | ₹362.1 | **−₹7.75 (−13.93 to −1.57)** | −2.1% | 0.014 |

**The lift wears off.** By week: +37%, +27%, then 10–14% in weeks 3 to 6, +7.5% in week 7 (not significant) and 0.0% in week 8 (CI −7.5% to +7.4%). It falls about 4.3 points a week (p = 0.002). The 8-week average of +15% overstates what the waiver would do from here on.

![Novelty](figures/m4_novelty.png)

**Robustness**

* A bootstrap (2,000 resamples) gives the same intervals: +0.068 to +0.125 night orders, −₹14.4 to −₹11.2 night margin, −₹13.7 to −₹1.7 total margin per customer.
* By city, free delivery raised night orders everywhere (Bengaluru +11%, Gurugram +22%, Hyderabad +10% with p = 0.06, Mumbai +18%) and cut night margin per customer by 29–38%. It raised total margin nowhere: Bengaluru +₹1.3 (p = 0.80), Gurugram −₹5.5 (p = 0.46), Mumbai −₹10.3 (p = 0.08), Hyderabad −₹23.3 (p = 0.002).
* The test could detect a 1.12-point change in conversion (80% power). The +0.35 points seen means any real effect on conversion is small.

**How this could still be wrong**

* Eight weeks can't show a habit that takes months. The trend points the other way, though: the gap closed instead of widening.
* Quoting only the +15% average would make the waiver look good. The weekly view doesn't.
* Extra free-delivery orders lower the store cost per order for everyone, which would blur a fully loaded comparison. That's why I compare margin before store cost.
* Service didn't suffer from the extra orders: on time 80.4% vs 80.3%, cancelled 4.2% vs 3.9%, refunded 4.5% vs 4.4%.
* With 8 metrics, one false positive is plausible. The night effects have p < 0.001. The total-margin effect (p = 0.014) misses a strict Bonferroni cut of 0.006 on its own and passes once adjusted for tenure (p = 0.004), so I'd call it likely rather than certain.
* Only one price was tested, so we know nothing about a smaller discount.

## Bonus

**Do night customers order more during the day? No.**

![Habit](figures/bonus_halo.png)

Night customers placed 3.45 orders in the 8 weeks before launch and 3.44 day orders in the 8 weeks after. Everyone else went from 3.40 to 3.44. Compared with customers who had the same number of orders before launch, night customers place 0.03 fewer day orders. The experiment agrees: free delivery raised night orders but not day orders.

**4-week night forecast.** There's no weekday pattern (p = 0.36). The control group is flat and the free-delivery group has decayed down to it, so both scenarios land at about 3,470 to 3,480 delivered night orders a week (80% interval ±75). Dropping free delivery shouldn't cost volume.

| Week of | Keep free delivery | End free delivery | 80% interval |
|---|---:|---:|---|
| 23 Nov | 3,494 | 3,464 | 3,420–3,568 |
| 30 Nov | 3,472 | 3,470 | 3,398–3,546 |
| 7 Dec | 3,476 | 3,476 | 3,402–3,550 |
| 14 Dec | 3,483 | 3,483 | 3,409–3,557 |

I backtested the method by fitting on weeks 3 to 6 and predicting weeks 7 and 8. Daily error was 3.1% (a naive last-week average gave 3.6%), the two-week total was within 1.4%, and 86% of days fell inside the 80% interval.

![Forecast](figures/bonus_forecast.png)

**Ask the data.** A dashboard tab where you type a question, Claude writes one SQL query, and the app shows the query next to the answer so you can check it. It only runs a single SELECT, with file and network access turned off. I tried a DROP, two statements at once and reading a server file; all were blocked. Four example questions work without an API key.

**The numbers behind the memo** (last 2 weeks' volume, ₹25 fee, no volume lost since the week-8 lift is zero)

| City | Orders / store-night | Weekly margin today | With the fee back | With 2 stores instead of 4 |
|---|---:|---:|---:|---:|
| Bengaluru | 42.8 | −₹8.0k | +₹6.9k | – |
| Mumbai | 39.6 | −₹12.3k | +₹2.1k | – |
| Gurugram | 22.9 | −₹35.5k | −₹27.1k | +₹5.1k |
| Hyderabad | 21.6 | −₹36.1k | −₹28.5k | +₹3.7k |

## M7 · How I used AI

**Where it helped.** I worked with Claude throughout: profiling the raw file for problems, drafting the DuckDB SQL, the statistics (Welch tests, delta method, weekly novelty test, bootstrap), the Streamlit dashboard and the ask-the-data feature.

**How I checked it.**

* Every cleaning step logs its row counts, so the before/after table is computed, not typed.
* I tested the UTC assumption instead of trusting it: all 1,543 cross-system pairs match to the second after +5:30.
* Store cost allocated plus unallocated has to equal 16 × 56 × ₹2,300. It does.
* I recomputed all 12 answers a second way, in plain pandas from the raw files with no shared code. They match exactly.
* The dashboard shows the same numbers as the notebook (night since launch: 29,343 orders, AOV ₹475, margin −₹24.4, on time 80.3%, repeat 85.7%).
* I re-ran the whole repo from a clean copy and got identical results.

**Where it was wrong.**

1. The first refund join matched 10,164 orders to 10,086 refunds, more matches than refunds, because it ran before duplicates were removed. The count check caught it.
2. The first forecast had "keep free delivery" below "end free delivery", because it compared raw order counts without allowing for the free-delivery group having 196 more customers. Keeping a discount can't lower orders, so I knew something was off.
3. Early profiling treated the ~180 pre-launch "night" rows a week as real orders. They were all refunds stamped at refund time, which led to the refund decision above.

## Next steps

Test a cheaper offer (first 3 night orders free) on new night customers only. Run the 2-store pilot in Gurugram and Hyderabad with a clear kill rule. Find out how much of the ₹2,300 is actually fixed. Follow night customers for 6 months to settle the habit question.
