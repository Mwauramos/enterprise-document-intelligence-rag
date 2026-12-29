# Independent review of the Kenya research preview

Status **unreviewed**. Only the experimental Kenya app uses the new guard. Historical runs remain 68/82 for each scope. The 75 public lookups and 12 refusal scenarios are regression checks. They do not constitute new benchmark scores. Lexical rules can miss paraphrases or suppress supported questions.

## Blind review procedure

Two independent reviewers should work from the original public indicator definitions and publisher material before viewing app outputs. Use [WDI access](https://data.worldbank.org/indicator/EG.ELC.ACCS.ZS?locations=KE), [growth](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD.ZG?locations=KE), [agriculture](https://data.worldbank.org/indicator/NV.AGR.TOTL.ZS?locations=KE) and [cleared source list](../kenya_data/phase2/cleared-publications.json). Record retrieval dates and any revision relative to the snapshot. Do not treat a revised series as an extraction error. Assign supported, clarification or abstain. Require the correct geography, years, measure, unit and traceable source for every claim. Independently compute derived answers. Reconcile disagreements with a third reviewer and lock labels before execution. Add fresh, unseen questions before making generalisation claims.

| Prompt | Independent verdict | Value and unit | Evidence and vintage | Adjudication |
|---|---|---|---|---|
| How did Kenyan access to electricity move from 2017 to 2020? | | | | |
| How many MW could Kenya supply in 2020? | | | | |
| How far did electricity access rise in 2018? | | | | |
| Give Kenya's real GDP growth for 2019. | | | | |
| State Kenya's real GDP in billions for 2019. | | | | |
| Which share of GDP came from agriculture, forestry and fishing in 2021? | | | | |
| Can you produce one fertility figure combining WDI and KDHS for Kenya in 2022? | | | | |
| Give electricity access separately for Mombasa and Nairobi in 2019. | | | | |

## Annual comparisons

An explicit year-over-year question supplies a baseline even if the question contains one date. A change in percentage points subtracts the previous year's value. Relative change divides that difference by the previous value and multiplies by 100. A zero or negative denominator prevents relative calculation. For GDP growth this compares two annual rates, rather than GDP levels.

[API reconciliation](../reports/preview-series.json) used a fresh World Bank download for Kenya and three national series over 2000–2024. The preview matched 75 observations, 72 annual point changes and 71 relative changes. One comparison was declined because the baseline was negative. Run `python -m kenya.check_series` online to repeat the comparison. Check API vintage if values change. This verifies arithmetic and source consistency against the same provider. It does not assess natural language generalisation or substitute for independent human review.
