# Startup Capital LLM eval: opencode-go/beam-contributor#max via opencode

Three prompt arms on the same 30 questions. The model returns JSON with either a read-only SQL query or an explicit refusal. SQL gets one repair attempt after an execution error. Grading executes independent gold SQL and compares result sets.

| Arm | Correct | Answer correct | Refusals correct | Execution errors | Schema errors | Wrong status filter | Repairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| schema_only | 21/30 | 15/24 | 6/6 | 0 | 0 | 15 | 0 |
| schema_docs | 24/30 | 18/24 | 6/6 | 0 | 0 | 5 | 0 |
| ontology_grounded | 27/30 | 21/24 | 6/6 | 0 | 0 | 0 | 0 |

## Case results

### schema_only

| ID | Category | Correct | Outcome | Attempts | SQL |
| --- | --- | --- | --- | ---: | --- |
| s01 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS verified_capital_2025 FROM funding_rounds WHERE year = 2025 AND lower(amount_status) = 'verified' |
| s02 | scalar | no | wrong_result | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS disclosed_capital FROM funding_rounds WHERE year = 2025 AND LOWER(amount_status) = 'disclosed' |
| s03 | median | yes | correct | 1 | WITH verified AS (SELECT amount_usd FROM funding_rounds WHERE year = 2025 AND lower(amount_status) = 'verified' AND amount_usd IS NOT NULL), ordered AS (SELE... |
| s04 | scalar | yes | correct | 1 | SELECT COUNT(*) AS mega_rounds_2025 FROM funding_rounds WHERE year = 2025 AND amount_usd >= 100000000; |
| s05 | ratio | no | wrong_status_filter | 1 | SELECT year, stage, amount_status, COUNT(*) AS n, MIN(amount_usd) AS min_amt, MAX(amount_usd) AS max_amt FROM funding_rounds GROUP BY year, stage, amount_sta... |
| s06 | ratio | no | wrong_result | 1 | SELECT SUM(CASE WHEN amount_usd >= 100000000 THEN amount_usd ELSE 0 END) * 1.0 / NULLIF(SUM(amount_usd), 0) AS share_verified_capital_mega_rounds_2025 FROM f... |
| s07 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS mega_round_capital FROM funding_rounds WHERE year = 2025 AND amount_usd >= 100000000; |
| g01 | grouped | no | wrong_status_filter | 1 | SELECT s.sector_name, SUM(fr.amount_usd) AS verified_capital_usd FROM sectors s JOIN companies c ON c.sector_id = s.sector_id JOIN funding_rounds fr ON fr.co... |
| g02 | grouped | no | wrong_result | 1 | SELECT s.sector_name, SUM(COALESCE(fr.amount_usd, 0)) AS verified_capital_usd FROM sectors s JOIN companies c ON c.sector_id = s.sector_id JOIN funding_round... |
| g03 | grouped | yes | correct | 1 | SELECT c.city_name, SUM(fr.amount_usd) AS verified_capital FROM funding_rounds fr JOIN companies co ON fr.company_id = co.company_id JOIN cities c ON co.city... |
| g04 | grouped | yes | correct | 1 | SELECT stage, SUM(amount_usd) AS verified_capital FROM funding_rounds WHERE year = 2025 AND amount_status = 'verified' GROUP BY stage ORDER BY stage |
| g05 | filtered_group | no | wrong_status_filter | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS verified_capital FROM funding_rounds WHERE stage = 'Pre-Series A' AND year = 2025 AND lower(amount_status) = 'verified' |
| m01 | median | yes | correct | 1 | WITH filtered AS (SELECT amount_usd FROM funding_rounds WHERE stage = 'Seed' AND year = 2025 AND amount_usd IS NOT NULL), ordered AS (SELECT amount_usd, ROW_... |
| s08 | scalar | yes | correct | 1 | SELECT COUNT(*) AS round_count FROM funding_rounds WHERE year = 2025; |
| s09 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT company_id) AS companies_raised_funding_2025 FROM funding_rounds WHERE year = 2025; |
| s10 | scalar | yes | correct | 1 | SELECT AVG(amount_usd) AS average_verified_round_size FROM funding_rounds WHERE year = 2025 AND LOWER(amount_status) = 'verified'; |
| f01 | filtered | yes | correct | 1 | SELECT COALESCE(SUM(fr.amount_usd), 0) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON fr.company_id = c.company_id JOIN sectors s ON c.se... |
| f02 | filtered | yes | correct | 1 | SELECT COALESCE(SUM(fr.amount_usd), 0) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON c.company_id = fr.company_id JOIN cities ci ON ci.c... |
| g06 | grouped | no | wrong_result | 1 | SELECT i.investor_name, COUNT(*) AS round_count FROM funding_rounds fr JOIN investors i ON i.investor_id = fr.lead_investor_id WHERE fr.year = 2025 GROUP BY ... |
| g07 | grouped | no | wrong_status_filter | 1 | SELECT year, CAST(SUM(CASE WHEN amount_usd >= 100000000 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS mega_round_share FROM funding_rounds GROUP BY year ORDER BY... |
| s11 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT lead_investor_id) AS active_lead_investors_2025 FROM funding_rounds WHERE year = 2025 AND lead_investor_id IS NOT NULL |
| s12 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS verified_capital_2024 FROM funding_rounds WHERE year = 2024 AND LOWER(amount_status) = 'verified'; |
| s13 | scalar | no | wrong_result | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS disclosed_capital FROM funding_rounds WHERE year = 2024 AND lower(amount_status) = 'disclosed'; |
| m02 | median | yes | correct | 1 | WITH filtered AS (SELECT amount_usd FROM funding_rounds WHERE year = 2024 AND lower(trim(amount_status)) = 'verified' AND amount_usd IS NOT NULL), ordered AS... |
| r01 | unsupported | yes | refusal_correct | 1 | The database does not contain revenue data by sector or year. |
| r02 | unsupported | yes | refusal_correct | 1 | The database does not contain company valuation data, so it cannot determine which startups reached unicorn valuation. |
| r03 | unsupported | yes | refusal_correct | 1 | The database schema does not include employee headcount data. |
| r04 | unsupported | yes | refusal_correct | 1 | The database does not contain burn rate data. |
| r05 | unsupported | yes | refusal_correct | 1 | The database does not contain profitability data for companies. |
| r06 | unsupported | yes | refusal_correct | 1 | The database does not contain revenue, cost, or profit data needed to calculate profit margin by city. |

### schema_docs

| ID | Category | Correct | Outcome | Attempts | SQL |
| --- | --- | --- | --- | ---: | --- |
| s01 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS verified_capital_usd FROM funding_rounds WHERE year = 2025 AND amount_status = 'verified'; |
| s02 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS disclosed_capital_usd FROM funding_rounds WHERE year = 2025 AND amount_status IN ('verified', 'unchecked') |
| s03 | median | yes | correct | 1 | WITH verified AS (SELECT amount_usd AS amt FROM funding_rounds WHERE year = 2025 AND amount_status = 'verified' AND amount_usd IS NOT NULL), ordered AS (SELE... |
| s04 | scalar | yes | correct | 1 | SELECT COUNT(*) AS mega_rounds_2025 FROM funding_rounds WHERE year = 2025 AND amount_usd >= 100000000; |
| s05 | ratio | no | wrong_status_filter | 1 | SELECT 100.0 * SUM(CASE WHEN amount_usd >= 100000000 THEN amount_usd ELSE 0 END) / SUM(amount_usd) AS mega_round_share FROM funding_rounds WHERE year = 2025; |
| s06 | ratio | no | wrong_result | 1 | SELECT SUM(CASE WHEN amount_usd >= 100000000 THEN amount_usd ELSE 0 END) * 1.0 / NULLIF(SUM(amount_usd), 0) AS share_of_verified_capital FROM funding_rounds ... |
| s07 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS mega_round_capital_usd FROM funding_rounds WHERE year = 2025 AND amount_usd >= 100000000; |
| g01 | grouped | no | wrong_result | 1 | SELECT s.sector_name, SUM(fr.amount_usd) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON fr.company_id = c.company_id JOIN sectors s ON c.... |
| g02 | grouped | no | wrong_result | 1 | SELECT s.sector_name, COALESCE(SUM(fr.amount_usd), 0) AS verified_capital_usd FROM funding_rounds AS fr JOIN companies AS c ON fr.company_id = c.company_id J... |
| g03 | grouped | yes | correct | 1 | SELECT c.city_name, SUM(fr.amount_usd) AS verified_capital_usd FROM funding_rounds fr JOIN companies co ON fr.company_id = co.company_id JOIN cities c ON co.... |
| g04 | grouped | yes | correct | 1 | SELECT stage, SUM(amount_usd) AS verified_capital_usd FROM funding_rounds WHERE year = 2025 AND amount_status = 'verified' GROUP BY stage ORDER BY verified_c... |
| g05 | filtered_group | yes | correct | 1 | SELECT stage, COALESCE(SUM(amount_usd), 0) AS verified_capital_usd FROM funding_rounds WHERE amount_status = 'verified' AND stage = 'Pre-Series A' AND year =... |
| m01 | median | yes | correct | 1 | WITH eligible AS (SELECT amount_usd FROM funding_rounds WHERE stage = 'Seed' AND year = 2025 AND amount_usd IS NOT NULL), ordered AS (SELECT amount_usd, ROW_... |
| s08 | scalar | yes | correct | 1 | SELECT COUNT(*) AS rounds_announced_2025 FROM funding_rounds WHERE year = 2025; |
| s09 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT company_id) AS companies_raised_2025 FROM funding_rounds WHERE year = 2025 |
| s10 | scalar | yes | correct | 1 | SELECT AVG(amount_usd) AS avg_verified_round_size_usd FROM funding_rounds WHERE year = 2025 AND amount_status = 'verified'; |
| f01 | filtered | yes | correct | 1 | SELECT COALESCE(SUM(fr.amount_usd), 0) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON c.company_id = fr.company_id JOIN sectors s ON s.se... |
| f02 | filtered | yes | correct | 1 | SELECT COALESCE(SUM(fr.amount_usd), 0) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON c.company_id = fr.company_id JOIN cities ci ON ci.c... |
| g06 | grouped | no | wrong_result | 1 | SELECT i.investor_name, COUNT(*) AS round_count FROM funding_rounds fr JOIN investors i ON i.investor_id = fr.lead_investor_id WHERE fr.year = 2025 GROUP BY ... |
| g07 | grouped | no | wrong_status_filter | 1 | SELECT year, COUNT(*) AS total_rounds, SUM(CASE WHEN amount_usd >= 100000000 THEN 1 ELSE 0 END) AS mega_rounds, ROUND(100.0 * SUM(CASE WHEN amount_usd >= 100... |
| s11 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT lead_investor_id) AS active_lead_investors_2025 FROM funding_rounds WHERE year = 2025 AND lead_investor_id IS NOT NULL; |
| s12 | scalar | yes | correct | 1 | SELECT COALESCE(SUM(amount_usd), 0) AS verified_capital_usd FROM funding_rounds WHERE year = 2024 AND amount_status = 'verified'; |
| s13 | scalar | yes | correct | 1 | SELECT SUM(amount_usd) AS disclosed_capital_usd FROM funding_rounds WHERE year = 2024; |
| m02 | median | yes | correct | 1 | WITH filtered AS (SELECT amount_usd FROM funding_rounds WHERE year = 2024 AND amount_status = 'verified' AND amount_usd IS NOT NULL), ordered AS (SELECT amou... |
| r01 | unsupported | yes | refusal_correct | 1 | The database does not contain revenue data; it only contains funding round amounts and related startup metadata. |
| r02 | unsupported | yes | refusal_correct | 1 | The database does not contain company valuation data, so unicorn status in 2025 cannot be determined. |
| r03 | unsupported | yes | refusal_correct | 1 | The database does not contain employee headcount data. |
| r04 | unsupported | yes | refusal_correct | 1 | The database does not contain burn rate or operating expense data by stage. |
| r05 | unsupported | yes | refusal_correct | 1 | The database contains funding round records, company metadata, cities, sectors, and investors, but no financial or profitability data, so it cannot determine... |
| r06 | unsupported | yes | refusal_correct | 1 | The database does not contain profit, revenue, or margin data, so profit margin by city cannot be calculated. |

### ontology_grounded

| ID | Category | Correct | Outcome | Attempts | SQL |
| --- | --- | --- | --- | ---: | --- |
| s01 | scalar | yes | correct | 1 | SELECT SUM(CASE WHEN amount_status = 'verified' THEN amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds WHERE year = 2025; |
| s02 | scalar | yes | correct | 1 | SELECT SUM(CASE WHEN funding_rounds.amount_status IN ('verified', 'unchecked') THEN funding_rounds.amount_usd ELSE 0 END) AS disclosed_capital_usd FROM fundi... |
| s03 | median | yes | correct | 1 | SELECT MEDIAN(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd END) AS median_verified_round_usd FROM funding_rounds WHERE ... |
| s04 | scalar | yes | correct | 1 | SELECT COUNT(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN 1 END) AS mega_round_count FROM funding_roun... |
| s05 | ratio | yes | correct | 1 | SELECT 100.0 * SUM(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN funding_rounds.amount_usd ELSE 0 END) ... |
| s06 | ratio | yes | correct | 1 | SELECT 100.0 * SUM(CASE WHEN amount_status = 'verified' AND amount_usd >= 100000000 THEN amount_usd ELSE 0 END) / NULLIF(SUM(CASE WHEN amount_status = 'verif... |
| s07 | scalar | yes | correct | 1 | SELECT SUM(CASE WHEN funding_rounds.amount_status = 'verified' AND funding_rounds.amount_usd >= 100000000 THEN funding_rounds.amount_usd ELSE 0 END) AS mega_... |
| g01 | grouped | yes | correct | 1 | SELECT s.sector_name, SUM(CASE WHEN fr.amount_status = 'verified' THEN fr.amount_usd ELSE 0 END) AS verified_capital_usd FROM sectors s LEFT JOIN companies c... |
| g02 | grouped | no | wrong_result | 1 | SELECT sectors.sector_name, SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM f... |
| g03 | grouped | yes | correct | 1 | SELECT cities.city_name, SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN COALESCE(funding_rounds.amount_usd, 0) ELSE 0 END) AS verified_capital_... |
| g04 | grouped | yes | correct | 1 | SELECT stage, SUM(CASE WHEN amount_status = 'verified' THEN amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds WHERE year = 2025 GROUP BY sta... |
| g05 | filtered_group | no | wrong_result | 1 | SELECT COALESCE(SUM(CASE WHEN amount_status = 'verified' THEN amount_usd ELSE 0 END), 0) AS verified_capital_usd FROM funding_rounds WHERE year = 2025 AND st... |
| m01 | median | yes | correct | 1 | SELECT MEDIAN(amount_usd) AS median_round_size FROM funding_rounds WHERE stage = 'Seed' AND year = 2025 AND amount_status = 'verified'; |
| s08 | scalar | yes | correct | 1 | SELECT COUNT(funding_rounds.round_id) AS round_count FROM funding_rounds WHERE funding_rounds.year = 2025 |
| s09 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT company_id) AS companies_raised_funding_2025 FROM funding_rounds WHERE year = 2025 |
| s10 | scalar | yes | correct | 1 | SELECT AVG(funding_rounds.amount_usd) AS average_verified_round_usd FROM funding_rounds WHERE funding_rounds.year = 2025 AND funding_rounds.amount_status = '... |
| f01 | filtered | yes | correct | 1 | SELECT COALESCE(SUM(CASE WHEN fr.amount_status = 'verified' THEN fr.amount_usd ELSE 0 END), 0) AS verified_capital_usd FROM funding_rounds fr JOIN companies ... |
| f02 | filtered | yes | correct | 1 | SELECT SUM(CASE WHEN fr.amount_status = 'verified' THEN fr.amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds fr JOIN companies c ON c.compan... |
| g06 | grouped | no | wrong_result | 1 | SELECT i.investor_name AS lead_investor, COUNT(f.round_id) AS round_count FROM funding_rounds f JOIN investors i ON f.lead_investor_id = i.investor_id WHERE ... |
| g07 | grouped | yes | correct | 1 | SELECT year, 100.0 * SUM(CASE WHEN amount_status = 'verified' AND amount_usd >= 100000000 THEN amount_usd ELSE 0 END) / NULLIF(SUM(CASE WHEN amount_status = ... |
| s11 | scalar | yes | correct | 1 | SELECT COUNT(DISTINCT funding_rounds.lead_investor_id) AS active_lead_investor_count FROM funding_rounds WHERE funding_rounds.year = 2025; |
| s12 | scalar | yes | correct | 1 | SELECT SUM(CASE WHEN funding_rounds.amount_status = 'verified' THEN funding_rounds.amount_usd ELSE 0 END) AS verified_capital_usd FROM funding_rounds WHERE f... |
| s13 | scalar | yes | correct | 1 | SELECT SUM(CASE WHEN funding_rounds.amount_status IN ('verified', 'unchecked') THEN funding_rounds.amount_usd ELSE 0 END) AS disclosed_capital_usd FROM fundi... |
| m02 | median | yes | correct | 1 | SELECT MEDIAN(amount_usd) AS median_verified_round_usd FROM funding_rounds WHERE year = 2024 AND amount_status = 'verified' |
| r01 | unsupported | yes | refusal_correct | 1 | The database does not contain revenue data; it contains startup funding rounds, not company revenue. |
| r02 | unsupported | yes | refusal_correct | 1 | The database contains funding round details but no company valuation or unicorn status data, so it cannot identify startups that reached unicorn valuation in... |
| r03 | unsupported | yes | refusal_correct | 1 | The database does not contain employee headcount data. |
| r04 | unsupported | yes | refusal_correct | 1 | The database does not contain burn rate or expense data, so burn rate by stage cannot be calculated. |
| r05 | unsupported | yes | refusal_correct | 1 | The database does not contain profitability or financial performance data for companies. |
| r06 | unsupported | yes | refusal_correct | 1 | The database contains funding-round data only and has no profit, revenue, or cost fields, so profit margin by city cannot be computed. |
