# Indian Startup Funding Rounds 2015 to 2026: data notes

## Source and license

- Dataset: Indian Startup Funding Rounds 2015 to 2026 (sample release).
- Publisher: Fliar Research, released October 2026.
- Source page: https://huggingface.co/datasets/fliarbi/indian-startup-funding
- Underlying source: Fliar Radar API, https://github.com/fliarbi/radar-api-mcp
- License: CC BY-NC 4.0, https://creativecommons.org/licenses/by-nc/4.0/
- This use is noncommercial portfolio and research work. Attribution is required.

## Sample scope

- The file is a 37 percent sample: 5,006 of 13,697 funding rounds.
- The sample keeps every record for a fixed subset of companies chosen by a hash of the company key. It is not a random sample of rounds.
- Coverage runs from January 2015 to June 2026. 2026 is a partial year and covers January to June only.
- Each row comes from news reporting and is linked to a source article where available.
- Figures computed from this file are sample findings. They are not full-market totals.

## Table and column meanings

`funding_rounds` has one row per funding round.

- `round_id`: stable 12 character round identifier.
- `company_id`: join key to `companies`.
- `lead_investor_id`: join key to `investors`. It is blank when the source named no lead or first investor.
- `announced_date`: date of the earliest report, formatted YYYY-MM-DD.
- `year`: announcement year.
- `stage`: normalised stage label such as Seed, Pre-Series A, Series A, Series B, Debt, Growth / PE, or Undisclosed. An empty source stage is stored as Unknown.
- `amount_usd`: round amount in US dollars. It is blank when the amount was not disclosed or failed the amount check.
- `amount_status`: how the amount was checked against the source sentence.
  - `verified`: the amount matched the money figure in the source sentence.
  - `unchecked`: an amount was present, but the source sentence had no parseable figure.
  - `failed_check`: the amount was blank because it did not match the source, exceeded a stage ceiling, or was a single source figure of 500 million dollars or more.
  - `not_disclosed`: the source did not disclose an amount.
- `investor_count`: number of distinct investors named in the round article.
- `news_mentions`: number of articles that reported the round.
- `news_source`, `news_url`: publisher domain and article link when retrievable. Both are blank for about 40 percent of rows.
- `fliar_profile_url`: company profile link when available.

`companies` has one row per company domain.

- `company_id`: surrogate primary key.
- `company_domain`: company website domain, the join key used by the dataset.
- `company_name`: company name.
- `city_id`: join key to `cities`.
- `sector_id`: join key to `sectors`.
- `founded_year`: company founding year.

`cities`, `sectors`, and `investors` are lookup tables.

- Blank city and sector values in the source are stored as `Unknown` so joins keep every round.
- Lead investor names are stored as provided. Basic casing variants may remain separate.

## Known limits

- Rounds that were never reported are missing. Coverage is stronger for larger and English reported deals.
- Amounts are as reported. Currency conversion to US dollars can drift over time.
- Stage labels mean different things in different markets. `Undisclosed` is a large stage bucket.
- Sector labels come from a company classifier, so some companies may be mislabelled.
- This sample is not a complete census and should not be presented as official government statistics.

## Citation

Fliar Research (2026). Indian Startup Funding Rounds 2015 to 2026 (sample release). Data: Radar API, https://github.com/fliarbi/radar-api-mcp. License CC BY-NC 4.0.
