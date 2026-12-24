# Tyranny and Freedom Predictor

A small site that scores 174 countries for two opposite things: tyranny (black) and voluntaryism (gold). The grey between them is milder government rule. The three always add up to 100%. A country with a government is never voluntaryist, so the gold number only shows how close it has come. It costs nothing to run and needs no keys or accounts beyond GitHub.

A gauge shows which way the world, and each country, has moved over the last ten years. Every score comes with its reasons, its margin of error and the full calculation, and all the data can be downloaded. The page keeps the two scores and the gauge in view. Everything else is a question with a one-line answer that opens for more.

Shown beside the scores, without changing them:

- **Solutions and problems**: twelve solutions (such as homeschooling, free markets, growing food and decentralization) against twelve problems, for the world and for every country.
- **Levels of consciousness**: Maslow's steps, with one number each. The top step, rejecting authority, is also part of the voluntaryism score.
- **The big questions**: societies that lived without rulers, the test of Mark Passio's claim about morality and freedom, how often books use the word voluntaryism, whether war counts as democide, and Liberland.
- **Do the sources agree?**: for each input, how well a second source matches it, and which inputs have only one source.

`guide.html` is a second page with practical steps for every solution, what makes each problem worse, and links and books.

## Put it online (about 10 minutes, all in the browser)

1. Go to github.com/new. Name the repository, choose **Public**, tick **Add a README file**, and create it.
2. Open **Settings**, then **Pages**. Under **Source**, choose **GitHub Actions**.
3. Go back to the main page of the repository. Choose **Add file**, then **Upload files**. Drag in everything from this unzipped folder and commit.
4. Check that a `.github` folder now appears in the file list. Computers often hide that folder, so it may not have uploaded. If it is missing, choose **Add file**, then **Create new file**, type `.github/workflows/update.yml` as the name, paste in everything from `workflow-copy.txt`, and commit.
5. Open the **Actions** tab and wait for the run to turn green (roughly 5 to 10 minutes the first time, because it downloads the full killing record). If no run has started, pick **Update the numbers and publish the site** and press **Run workflow**.

The site is then at `https://YOUR-NAME.github.io/REPOSITORY-NAME/`. To link straight to a country, add its three-letter code, for example `#USA`. To link straight to a question, add its name, for example `#war`, `#lives`, `#levels`, `#liberland` or `#sources`.

## Replacing an older version

Upload everything over the old files, including the `data` folder. The next run downloads the newest numbers again.

## What updates, and when

The job runs every day at 06:23 UTC, by itself. A number moves when its source publishes something new. The page shows the last check, the next one, and a log of every score that moved by half a point or more, with the reason. The full log is in `data/changes.json`. A page left open also looks for new numbers every 30 minutes.

GitHub pauses schedules on repositories that look inactive for 60 days. The job switches its own schedule back on at every run, so this should not happen. If the page ever says **Update overdue**, open the **Actions** tab and press **Run workflow**.

| Data | Source | New data |
|---|---|---|
| Killings of civilians by governments, war deaths, conflict deaths | UCDP, Uppsala University | Monthly, about the 20th. Verified yearly each June |
| Every armed conflict since 1946 and the governments in it | UCDP/PRIO Armed Conflict Dataset | Yearly, June |
| Second rating of repression | Freedom House, via Our World in Data | Yearly, spring |
| Who can be drafted, and for how long | The World Factbook (copy of September 2026) and Wikipedia | By hand |
| Experts' ratings of repression, forced labor and government ownership, and rulers since 1789 | V-Dem Institute | Yearly, March |
| Births registered, compulsory schooling | World Bank, UNICEF and UNESCO | Yearly |
| Government spending | IMF | April and October |
| Four questions on obeying authority | European and World Values Surveys | By hand, every five years or so |
| Prices, food insecurity, military spending, tobacco use, farm work | World Bank | Yearly |
| Money held in decentralized finance | DefiLlama | Daily |
| Trust in other people | European and World Values Surveys, via Our World in Data | Every five years or so |
| Homeschooling law, crypto rank, organic farmland, freedom to choose, COVID orders | See the source table on the page | By hand |
| Taxes, population | UNU-WIDER and UN, via Our World in Data | Yearly |
| Modern slavery | Walk Free, Global Slavery Index 2023 | By hand, when a new edition appears |
| Word use (shown, never scored) | Google Books, Wikimedia | Yearly and monthly |
| News pulse (shown, never scored) | GDELT | Daily |

## What happens when something breaks

- A source that is down, cut off or changed is skipped, and its last good copy stays in use. The page says so.
- Totals that look impossible, or that jump too far at once, are not published. The same goes when V-Dem and Freedom House, or the killing records and the experts, suddenly stop agreeing. The last good numbers stay up and GitHub emails you.
- If the data file itself is damaged, the page falls back to `data/seed.js`, the copy that shipped with it.
- Every July the model retrains on the new yearly data. A new model is used only if it does at least about as well as the old one in the back-test.

## The math

**Tyranny** = (killing and war + repression + forced labor, the draft and taxes) ÷ 3

**Voluntaryism** = freedom from tyranny × people who reject authority × independence from government

Every part runs from 0 to 100. Voluntaryism multiplies its parts because all three are needed at the same time. Tyranny and voluntaryism can never add up to more than 100%, because voluntaryism can only grow out of the freedom that tyranny leaves.

A country counts as voluntaryist only if all three voluntaryism parts reach at least 95 and no government rules any of its territory. None does.

- **Killing and war**: average of three numbers. The forecast chance that the government deliberately kills 25 or more civilians in the next 12 months, V-Dem's expert rating of political killing, and war. War has two halves: war deaths a year counted for the government over five years (log scale, 25 is 0 and 50,000 is 100), and the number of wars it was in at a time (each adds 25, up to 100).
- **Repression**: average of two independent ratings. V-Dem's scores for civil liberties and for how well the law binds the government, averaged and reversed, and 100 minus Freedom House's score.
- **Forced labor, the draft and taxes**: average of four numbers. Forced labor (V-Dem), people in modern slavery per 1,000 (Walk Free, log scale from 0.5 to 104.6), taxes as a share of yearly economic output (GDP), and the draft. The draft has two halves: who is called up (nobody 0, allowed by law 33, some 67, everyone or all men 100) and for how long (24 months or more is 100).
- **Freedom from tyranny**: (100 − killing and war) × (100 − repression) × (100 − forced labor, the draft and taxes).
- **People who reject authority**: the lowest of four survey answers, because someone who rejects authority would be expected to give all four. They are: more respect for authority would be a bad thing, it is not essential to democracy that people obey their rulers, obedience was not picked as an important thing to teach children, and a strong leader who ignores parliament and elections would be bad.
- **Independence from government**: how much of life the government leaves alone, but never more than the share of people who reject authority. A collapsed government therefore earns nothing by itself. It multiplies two averages: births not registered and childhood years without required schooling (out of 18), and the share of the economy the government neither spends nor owns.

**How war deaths are counted.** In a war against an armed group, all deaths are counted for the government fighting it. In a war between governments, they are counted for each government fighting outside its own country, so being invaded adds nothing and fighting back across the border does. If a government joins someone else's war, the deaths are counted for the government it helped, and the war itself for both. UN peacekeeping in Mali and the Central African Republic, where 49 to 63 countries sent troops, is left out. Rummel kept war deaths apart from democide. This site counts both and shows each one by itself.

The four kinds of rule on the page (slavery, ruling kings, unelected rulers, government) use V-Dem ratings: forced labor below 1.5 out of 4, a hereditary head of state who controls the cabinet, an electoral democracy score below 0.5, and any government rule at all. They are shown for context and do not change the scores.

Where a number is missing, births are counted as fully registered, schooling as 10 years, and spending as the typical (median) value. Missing taxes, slavery or draft figures are left out of the average. Countries that were never surveyed get an estimate based on how tyrannical their government is. The page marks each one.

The definitions of democide, statism, authority and voluntaryism follow the Health Revealed slides and the GovernmentScam paper.

The killing forecast is a logistic regression on six facts. The page shows each one for every country, and the full back-test. `pipeline/train.py` rebuilds everything from the raw public data.

## The direction gauge

The scores are worked out again for every year since 1995 with the same formula. Killing, war, repression (both sources), political killing, forced labor and government ownership are measured every year. Freedom House's 0 to 100 scores begin in 2002, so earlier years use its 1 to 7 ratings, turned into points with its own table. Modern slavery, taxes, the draft, spending, births, schooling, survey answers and population are held at today's values, because many of them are missing for some countries or years. Any change therefore comes from something that was measured again. The gauge compares now with ten years before the newest expert ratings. A direction is called only when the world moves by at least 1 point, or a country by at least 2.

## Margins of error

Each score has a 90% range. It comes from redrawing every uncertain input 4,000 times: V-Dem's expert disagreement, the gap between V-Dem and Freedom House, the killing forecast's uncertainty, UCDP's low and high counts of war deaths, and survey error (or estimation error where a country was never surveyed). Taxes, the draft, spending, births, schooling and slavery rates come without published margins, so they are not included. The effect of weighting the parts differently is tested separately.

## Solutions and problems

Twelve themes, each with one measured solution and one measured problem. They follow the topic lists in the Health Revealed summary. All 83 solution topics and 110 problem topics from that summary are sorted into the themes and shown on the page, plus six that belong to its approach (homeschooling, decentralized finance, alternative economics, growing food, permaculture and decentralization). `data/topics.csv` says which ones have a number.

**Why they are not in the scores.** This was tested. Only 62 of 174 countries have all 24 measures. Property rights, religious freedom and obedience are already counted in the scores. Adding the 24 as a fourth part leaves the order of countries almost the same (rank correlation 0.996 for tyranny and 0.993 for voluntaryism). `effect()` in `pipeline/solutions.py` repeats the test at every update, and the page shows the result.

**Where countries stand.** For each measure, a country is compared with all others that have a number. Its solutions standing is the share of countries it has more of the solution than, averaged over its solutions. Problems work the same way. At least 8 of each 12 measures are needed. The code is `standing()` in `pipeline/solutions.py`.

**The morality test.** The ImmoralityScam paper writes freedom as F = (Fmax - a) + a x M, where M is morality: the absence of aggression. The test uses aggression by officials (corruption, torture, political killing) and by ordinary people (murder, political violence by groups, modern slavery), and a freedom measure that contains none of them (political freedom, property, movement). The result is a strong link for officials (0.81), a weak one for ordinary people (0.29), and no strict proportion, because the line does not pass through zero. `morality()` recalculates it at every update. The outside check (0.75) was done once by hand with the Corruption Perceptions Index 2023 and Freedom House 2022.

**If a source fails**, that measure keeps its last good copy. If the whole section fails, it is hidden and the scores are published as usual.

**Entered by hand**, in `data/state/`: `homeschool.csv` (allowed, strict, banned or unclear), `crypto.csv` (top 20), `organic.csv`, `choice.csv` (freedom to choose and someone to count on) and `covid_orders.csv` (finished). To update one, replace the numbers and keep the column names. The definitions and facts next to the bars are in `index.html`, in the lists `SP` and `facts`.

## The starting copy

The files in this folder hold the numbers of December 2026, so the page works before its first update. In them, killings go up to December 2025, wars up to December 2024, and Freedom House's own scores start in 2015 (earlier years come from its ratings). The first automatic run replaces all three with the complete records, so some scores will move on that day.

## The sources, checked against each other

`agreement()` in `pipeline/extras.py` measures how well two sources match, at every update, for killing, repression, forced labor and the draft. Four more checks (war, taxes, government spending and government ownership) were done once by hand against World Bank figures and are kept in `data/state/crosschecks.csv`. Rejecting authority, births and required schooling have only one source, and the page says so.

## The data

`data/scores.csv` has every score and input for today, `data/trend.csv` has every year since 1995, `data/solutions.csv` has every solution and problem measure, and `data/standings.csv` has the standings and the morality test. `data/CODEBOOK.md` explains each column. All of them are also on the published site, for example at `https://YOUR-NAME.github.io/REPOSITORY-NAME/data/scores.csv`.

## The reasons behind each score

The page explains every country from the same data that feeds its score. The restrictions listed under repression are V-Dem expert ratings for 18 freedoms, put into plain words that follow the level the experts chose. Together those 18 ratings account for about 98% of the variation in V-Dem's civil liberties index and 94% in its rule of law index. "What would have to change" compares the three voluntaryism parts with the goal of 95, and works out the score if the government disappeared but beliefs stayed the same.

## Changing things

- **Weights or parts**: the `score` function in `pipeline/update.py`. Change the matching formula text in `index.html` too.
- **New slavery index or values survey**: edit `data/state/slavery.csv` or `data/state/minds.csv`.
- **A draft starts or ends**: edit `data/state/draft.csv`. `level` is 0 (none), 1 (allowed by law), 2 (some are called up) or 3 (everyone or all men), and `months` is the time served.
- **The examples of life without rulers**: the list `LIVES` in `index.html`.
- **The guide**: `guide.html`. It is a plain page, so the text can be edited directly.
- **Words and colors**: `index.html`. The sentences for each freedom are in the list called `FR`, in the same order as `FREEDOMS` in `pipeline/spec.py`.
- **The scoring method itself**: also raise `FORMAT` in `pipeline/update.py` by one, so the change log does not mistake a new method for news.

## Please cite the data

UCDP and V-Dem are free on condition that they are cited.

- Davies, Pettersson and Öberg (2026), Organized violence 1989-2025, and violent political protests, *Journal of Peace Research* 63(4).
- Sundberg and Melander (2013), Introducing the UCDP Georeferenced Event Dataset, *Journal of Peace Research* 50(4).
- Hegre, Croicu, Eck and Högbladh (2020), Introducing the UCDP Candidate Events Dataset, *Research & Politics*.
- Coppedge et al. (2026), V-Dem Country-Year Dataset v16, Varieties of Democracy Project.
- UNU-WIDER Government Revenue Dataset (2025). Our World in Data.
- Walk Free (2023), Global Slavery Index 2023.
- Gleditsch et al. (2002), Armed Conflict 1946-2001: A New Dataset, *Journal of Peace Research* 39(5).
- Freedom House (2026), Freedom in the World 2026.
- The World Factbook, public domain, through the factbook.json project. Wikipedia, Conscription (CC BY-SA).
- Google Books Ngram Viewer. Wikimedia pageviews.
- Ulfelder and Valentino, state-led mass killing episodes, Early Warning Project.
- Human Freedom Index 2025, Cato Institute and Fraser Institute (outside check only).
- EVS/WVS (2022), Joint EVS/WVS 2017-2022 Dataset, tables by GESIS.
- World Bank World Development Indicators. IMF World Economic Outlook.
- Helliwell et al. (2023), World Happiness Report 2023 (Gallup World Poll).
- Hale et al. (2021), Oxford COVID-19 Government Response Tracker, *Nature Human Behaviour* 5.
- Neundorf et al. (2024), Varieties of Indoctrination, *Perspectives on Politics* 22(3).
- Chainalysis 2026 Global Crypto Adoption Index. DefiLlama.
- FiBL and IFOAM organic farmland data, and homeschooling law, both through Wikipedia's country tables (CC BY-SA).
- The GDELT Project.

Font: Archivo, SIL Open Font License 1.1.

## License

The code is under the MIT License (see `LICENSE`). The source data keep the licenses of the organizations that publish them. To cite this project, use `CITATION.cff`, which GitHub shows as **Cite this repository**.
