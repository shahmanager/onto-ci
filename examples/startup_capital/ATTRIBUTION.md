# Attribution and data license

The file `india_startup_funding_sample.csv` and the SQLite database derived from it come from:

Fliar Research (2026). Indian Startup Funding Rounds 2015 to 2026 (sample release). Data: Radar API, https://github.com/fliarbi/radar-api-mcp.

- Dataset page: https://huggingface.co/datasets/fliarbi/indian-startup-funding
- License: Creative Commons Attribution NonCommercial 4.0 International, CC BY-NC 4.0
- License text: https://creativecommons.org/licenses/by-nc/4.0/

Changes made for this repository:

- Copied the public sample CSV without changing source rows.
- Built a normalized SQLite database with lookup tables for cities, sectors, investors, and companies.
- Replaced blank city and sector values with `Unknown` so joins keep every round.
- Preserved blank lead investor values as null foreign keys.

The data is used for noncommercial portfolio and research work. Any reuse must keep attribution and follow CC BY-NC 4.0. OntoCI source code remains MIT licensed. The data license does not change the code license.
