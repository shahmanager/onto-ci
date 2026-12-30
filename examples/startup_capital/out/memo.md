# Indian startup capital in 2025

## Scope
This memo uses the Fliar Research Indian Startup Funding Rounds 2015 to 2026 sample: 5,006 rounds and 2,163 companies. The file is a fixed 37 percent company hash subset of the full dataset, so every number here is a sample finding. License: CC BY-NC 4.0. Coverage runs from January 2015 to June 2026; 2026 is a partial year and is excluded from the 2025 comparison below.

## What changed in 2025
- Verified capital reached $7.14B in 2025 across 384 announced rounds and 326 funded companies. That is 32.4 percent below the $10.56B recorded in 2024.
- The median verified round moved to $7.0M from $5.6M in 2024, a change of +25.0 percent.
- Mega rounds of at least $100M accounted for 39.1% of verified capital in 2025, down from 52.3% in 2024. The sample records 18 verified mega rounds in 2025.

## Where the money went
- Fintech led sectors with $1.44B, equal to 20.1% of 2025 verified capital.
- The top three cities by verified capital were Bengaluru, Mumbai, New Delhi. Together they held 70.9% of 2025 verified capital.
- The Undisclosed stage bucket held $3.94B, or 55.3% of 2025 verified capital. Stage splits are only as reliable as the stage labels behind them.
- The most active lead investors in the sample for 2025 were Accel with 7 rounds; InfoEdge Ventures with 5 rounds; Enrission India Capital, GVFL, Peak Xv Partners, and Rainmatter with 4 rounds each.

## Recommendations
1. Separate capital volume from round quality. Total verified capital fell while the median verified round rose and mega round share cooled. A headline total alone hides that mix shift.
2. Use the city and sector lenses together. Fintech and the top three cities carry concentrated capital, so a sector thesis without a city coverage plan will miss where deals clear.
3. Fix stage hygiene before allocating by stage. More than half of 2025 verified capital sits in the Undisclosed stage bucket. Review those rounds manually before treating stage as an allocation signal.
4. Keep the evidence loop visible. Every figure in this memo comes from a curated ontology metric with a generated SQL query, so an analyst can audit or rerun any claim.

## Risks and data limits
- Sample risk: the 37 percent company hash subset is not a random sample of rounds and is not a market census.
- Coverage risk: unreported rounds are missing, and news coverage is stronger for larger and English reported deals.
- Amount risk: capital metrics use only verified amounts. Amount labels can fail source checks, and USD conversion can drift over time.
- Label risk: stage labels vary across markets and sectors come from a company classifier, so some labels may be wrong.
- Timing risk: 2026 covers January to June only, so any 2026 comparison to a full year is incomplete.

## Evidence appendix

| # | Question | Answer | SQL |
| --- | --- | --- | --- |
| 1 | What is the total round count? | round_count: 5,006 | SELECT COUNT(funding_rounds.round_id) AS round_count FROM funding_rounds AS funding_rounds |
| 2 | How many companies raised funding? | funded_company_count: 2,163 | SELECT COUNT(DISTINCT funding_rounds.company_id) AS funded_company_count FROM funding_rounds AS funding_rounds |
| 3 | What was verified capital in 2025? | verified_capital_usd: $7.14B | SELECT SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds AS funding_rounds WHERE year = 2025 AND funding_rounds.amount_status = 'verified' |
| 4 | What was verified capital in 2024? | verified_capital_usd: $10.56B | SELECT SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds AS funding_rounds WHERE year = 2024 AND funding_rounds.amount_status = 'verified' |
| 5 | What was the median verified round size in 2025? | median_verified_round_usd: $7.0M | SELECT MEDIAN(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd END) AS median_verified_round_usd FROM funding_rounds AS funding_rounds WHERE year = 2025 AND funding_rounds.amount_status = 'verified' |
| 6 | What was the median verified round size in 2024? | median_verified_round_usd: $5.6M | SELECT MEDIAN(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd END) AS median_verified_round_usd FROM funding_rounds AS funding_rounds WHERE year = 2024 AND funding_rounds.amount_status = 'verified' |
| 7 | What was the mega round share in 2025? | mega_round_share_pct: 39.1% | SELECT 100.0 * SUM(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN funding_rounds.amount_usd ELSE 0 END) / NULLIF(SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END), 0) AS mega_round_share_pct FROM funding_rounds AS funding_rounds WHERE year = 2025 |
| 8 | What was the mega round share in 2024? | mega_round_share_pct: 52.3% | SELECT 100.0 * SUM(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN funding_rounds.amount_usd ELSE 0 END) / NULLIF(SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END), 0) AS mega_round_share_pct FROM funding_rounds AS funding_rounds WHERE year = 2024 |
| 9 | How many mega rounds were announced in 2025? | mega_round_count: 18 | SELECT SUM(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN 1 ELSE 0 END) AS mega_round_count FROM funding_rounds AS funding_rounds WHERE year = 2025 |
| 10 | What was verified capital by sector in 2025? | 49 rows; top: Fintech ($1.44B) | SELECT sectors.sector_name AS sector_name, SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM companies AS companies LEFT JOIN funding_rounds AS funding_rounds ON funding_rounds.company_id = companies.company_id AND year = 2025 AND funding_rounds.amount_status = 'verified' JOIN sectors AS sectors ON companies.sector_id = sectors.sector_id GROUP BY sectors.sector_name ORDER BY SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) DESC |
| 11 | Top 5 cities by verified capital in 2025 | 5 rows; top: Bengaluru ($2.24B) | SELECT cities.city_name AS city_name, SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM companies AS companies JOIN cities AS cities ON companies.city_id = cities.city_id LEFT JOIN funding_rounds AS funding_rounds ON funding_rounds.company_id = companies.company_id AND year = 2025 AND funding_rounds.amount_status = 'verified' GROUP BY cities.city_name ORDER BY SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) DESC LIMIT 5 |
| 12 | What was verified capital by stage in 2025? | 20 rows; top: Undisclosed ($3.94B) | SELECT funding_rounds.stage AS stage, SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds AS funding_rounds WHERE year = 2025 AND funding_rounds.amount_status = 'verified' GROUP BY funding_rounds.stage ORDER BY SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) DESC |
| 13 | How many rounds were announced in 2025? | round_count: 384 | SELECT COUNT(funding_rounds.round_id) AS round_count FROM funding_rounds AS funding_rounds WHERE year = 2025 |
| 14 | How many companies raised funding in 2025? | funded_company_count: 326 | SELECT COUNT(DISTINCT funding_rounds.company_id) AS funded_company_count FROM funding_rounds AS funding_rounds WHERE year = 2025 |
| 15 | What was round count by lead investor in 2025? | 257 rows; top: Accel (7) | SELECT investor_name AS lead_investor_name, COUNT(funding_rounds.round_id) AS round_count FROM funding_rounds AS funding_rounds JOIN investors AS investors ON funding_rounds.lead_investor_id = investors.investor_id WHERE year = 2025 GROUP BY investor_name ORDER BY COUNT(funding_rounds.round_id) DESC |

Source: Fliar Research (2026). Indian Startup Funding Rounds 2015 to 2026 (sample release). Data: Radar API, https://github.com/fliarbi/radar-api-mcp. License CC BY-NC 4.0.
