# Codebook

Every file here is rewritten by the daily update.

## scores.csv: one row per country, today

| Column | Meaning |
|---|---|
| iso3, country | Three-letter country code and name |
| tyranny | Tyranny score, 0 to 100. Average of killing_and_war, repression, and forced_labor_draft_and_taxes |
| tyranny_low90, tyranny_high90 | 90% range for the tyranny score |
| voluntaryism | Voluntaryism score, 0 to 100. freedom_from_tyranny x reject_authority x independence_from_government / 10,000 |
| voluntaryism_low90, voluntaryism_high90 | 90% range for the voluntaryism score |
| milder_government_rule | 100 - tyranny - voluntaryism |
| rank_tyranny, rank_voluntaryism | 1 is the highest score |
| killing_and_war | Average of killing_forecast_points, political_killing_points and war_points |
| repression | Average of repression_vdem and repression_freedom_house |
| forced_labor_draft_and_taxes | Average of forced_labor_points, modern_slavery_points, tax_pct_gdp and draft_points. Missing parts are left out |
| freedom_from_tyranny | (100 - killing_and_war)(100 - repression)(100 - forced_labor_draft_and_taxes) / 10,000 |
| reject_authority | Lowest of four survey answers, in percent. Estimated from the tyranny score where reject_authority_surveyed is 0 |
| independence_from_government | Average of births not registered and childhood years without required schooling, times the share of the economy not spent or owned by the government. Never more than reject_authority |
| chance_kills_25, _100, _1000 | Chance in percent that the government deliberately kills at least that many civilians in the next 12 months |
| chance_more_repressive, chance_less_repressive | Chance in percent that the repression score rises or falls by 3 points or more within two years of the newest ratings |
| civilians_killed_12m | Civilians deliberately killed by the government in the last 12 months (UCDP best estimate) |
| civilians_killed_prior_48m | The same, for the four years before that |
| conflict_deaths_12m | All deaths from organized violence inside the country in the last 12 months |
| political_killing_rating | V-Dem v2clkill, 0 (systematic) to 4 (none) |
| civil_liberties, rule_of_law | V-Dem v2x_civlib and v2x_rule, times 100 |
| forced_labor_rating | Average of V-Dem v2clslavem and v2clslavef, 0 (widespread) to 4 (almost none) |
| modern_slavery_per_1000 | Walk Free estimate for 2021 |
| tax_pct_gdp | Taxes including social contributions, percent of GDP (UNU-WIDER) |
| war_deaths_per_year_counted | War deaths counted for this government, average per year over the last five years on record (UCDP best estimate). In wars between governments, only deaths outside its own country count. Deaths in wars it only joined are counted for the government it helped |
| wars_at_a_time | Armed conflicts (25 or more battle deaths a year) it fought in or sent troops to, average per year over the last five years on record. UN peacekeeping in Mali and the Central African Republic is left out |
| war_deaths_counted_since_1989, years_at_war_since_1946 | The same counts over the whole record |
| killing_forecast_points | The same as chance_kills_25 |
| political_killing_points | 100 x (1 - political_killing_rating / 4) |
| war_points | Average of two halves: war deaths a year on a log scale from 25 (0) to 50,000 (100), and 25 points for each war at a time, up to 100 |
| repression_vdem | 100 - average of civil_liberties and rule_of_law |
| repression_freedom_house | 100 - Freedom House's total score |
| draft_level | 0 no draft, 1 allowed by law or sources disagree, 2 some people are called up, 3 everyone or all men |
| draft_months | Months served. The middle of a range, or the only number given |
| draft_points | Average of draft_level x 100 / 3 and draft_months / 24 x 100, up to 100. Only the first half where the months are unknown |
| forced_labor_points | 100 x (1 - forced_labor_rating / 4) |
| modern_slavery_points | modern_slavery_per_1000 on a log scale from 0.5 (0) to 104.6 (100) |
| births_registered_pct, compulsory_school_years | World Bank |
| gov_spending_pct_gdp | IMF |
| state_ownership_rating | V-Dem v2clstown, 0 (almost everything) to 4 (very little) |
| population | United Nations, via Our World in Data |

## trend.csv: one row per country and year, since 1995

The same formula for every year. Killing, war, repression, forced labor, political killing and government ownership are measured again each year. Modern slavery, taxes, the draft, spending, births, schooling, survey answers and population are held at today's values. civilians_killed_per_year_5y, war_deaths_per_year_counted and wars_at_a_time are five-year averages.

## solutions.csv: one row per country and measure

Twelve solutions and twelve problems, shown beside the main scores and never part of them. `value` is the newest number, for the year in `year`. `earlier_value` is the number for `earlier_year`, where the measure is repeated. Expert ratings are put on a 0 to 100 scale where 100 means the most of that solution or problem.

| Measure | Theme, side | Meaning | Source |
|---|---|---|---|
| ask | learning, solution | How often pupils discuss what they are taught in history class | V-Dem v2edcritical |
| curriculum | learning, problem | How far a national authority sets the curriculum | V-Dem v2edcentcurrlm |
| property | money, solution | Private property rights | V-Dem v2xcl_prpty |
| moneyloss | money, problem | Percent of its buying power the money lost over ten years: 100 x (1 - prices ten years earlier / prices now) | World Bank FP.CPI.TOTL |
| organic | food, solution | Percent of farmland that is organic, 2020 | FiBL, via Wikipedia |
| hunger | food, problem | Percent of people with moderate or severe food insecurity, three-year average | World Bank SN.ITK.MSFI.ZS |
| local | power, solution | Elected local governments free from interference | V-Dem v2xel_locelec |
| oneman | power, problem | Rule by personal authority | V-Dem v2x_neopat |
| groups | community, solution | Independent groups and how active people are in them | V-Dem v2csprtcpt |
| camps | community, problem | Political polarization | V-Dem v2cacamps |
| media | media, solution | Alternative sources of information | V-Dem v2xme_altinf |
| mislead | media, problem | Government spreading false information at home on social media | V-Dem v2smgovdom, reversed |
| organize | tech, solution | Ordinary people using social media to organize | V-Dem v2smorgavgact |
| watch | tech, problem | Government monitoring of social media | V-Dem v2smgovsmmon, reversed |
| choose | self, solution | Percent satisfied with their freedom to choose their life, 2020-2022 | Gallup, World Happiness Report 2023 |
| obey | self, problem | Percent who pick obedience as important for children, 2017-2022 | EVS/WVS |
| faith | belief, solution | Freedom of religion | V-Dem v2clrelig |
| ideology | belief, problem | Government promoting an ideology to justify its rule | V-Dem v2exl_legitideol |
| listen | peace, solution | Leaders respecting counterarguments | V-Dem v2dlcountr |
| military | peace, problem | Military spending, percent of GDP | World Bank MS.MIL.XPND.GD.ZS |
| notobacco | health, solution | Percent of adults who do not use tobacco | World Bank SH.PRV.SMOK, reversed |
| covid | health, problem | Days in 2020-2022 with a stay-at-home requirement somewhere in the country (level 2 or 3), out of 1,096 | Oxford tracker C6M |
| support | healing, solution | Percent with someone to count on, 2020-2022 | Gallup, World Happiness Report 2023 |
| violence | healing, problem | Political violence by non-state groups | V-Dem v2caviol |

## standings.csv: one row per country

| Column | Meaning |
|---|---|
| solutions_standing | Average share of countries this one has more of a solution than, 0 to 100 |
| problems_standing | The same for problems, so 100 is the worst |
| morality_officials | Average of no_corruption, no_torture and no_killing |
| morality_people | Average of no_homicide, no_groups and no_slavery. Empty if one is missing |
| morality_all | Average of all six |
| freedom | Average of V-Dem v2x_clpol, v2xcl_prpty and v2xcl_dmove, times 100 |
| no_corruption | 100 - 100 x V-Dem v2x_corr |
| no_torture, no_killing | V-Dem v2cltort and v2clkill, as a percentage of the best rating |
| no_homicide | Murders per 100,000 (World Bank VC.IHR.PSRC.P5), on a log scale where 0.2 or fewer is 100 and 50 or more is 0 |
| no_groups | 100 minus political violence by groups other than the government (V-Dem v2caviol) |
| no_slavery | Modern slavery per 1,000 (Walk Free), on a log scale where 0.5 is 100 and 104.6 is 0 |

## topics.csv: every topic from the Health Revealed summary

One row per topic, with its side, its theme, and the measure that covers it, if any.

## Other files

- **latest.json, latest.js**: everything the page shows.
- **changes.json**: every score that moved between two updates, with the reason.
- **history.csv**: the world scores on each day the site was updated.
- **validation.json, model.json**: the back-tests and the fitted forecasts.
- **forecasts/**: the forecasts as they were made, kept for grading later.
- **state/**: the newest good copy of every source. `draft.csv` holds the draft rules in words, with the second source and whether the two disagree. `wars.csv` lists every armed conflict and the governments in it.
