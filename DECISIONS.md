# Decisions

## SEC-02: typed config (23 Dec)

- **Strict validation.** Every model uses `extra="forbid"` and `strict=True`. A misspelt key or a string where an int belongs is an error, not a silent default.
- **Deep merge.** Override files change only the keys they name. Lists and scalars are replaced, not merged.
- **Hash.** SHA-256 of the resolved config, serialised with sorted keys. It is computed after merging, so two files that produce the same settings give the same hash.
- **Limit checks always run.** The embedder and reranker token checks apply even when the reranker is off. A config that would break if the reranker were turned on is rejected up front.
- **Header counted only when on.** The header budget is added to the token checks only when `chunking.header` is true.

## SEC-03: data download (31 Dec)

- **Manual download, no download script.** The files are downloaded in a browser at the pinned commit and copied into `data/raw/`. The code reads local files only. This departs from the backlog, and SEC-22's one-command reproduction will need this step documented or automated.
- **Check, not fetch.** `python -m secrag.data.check` verifies the question count, every referenced PDF and the query token budget. It prints counts and filing names only.
- **Query budget excludes special tokens.** The config limit checks add them separately.
- **Leak test skips without data.** A skip means the check did not run, so it gives no protection on a fresh clone or in CI.
- **One question exceeds the query budget.** Of 150 questions, one is 173 tokens against a budget of 96 (median 32, p95 82, next longest 96). Chunk size stays at 384 and the reranker is unchanged, because a live system also receives long queries and may not be able to use a larger model. The check allows exactly one.
- **To do in SEC-09.** Choose how to handle a long query (for example truncate the chunk or the query), count the truncated pairs (the backlog expects zero), and report that question's result. One real case is too few to judge a policy, so also test with made-up long queries.

## SEC-04: pages with no extractable text (1 Jan)

- Parser: pypdfium2. 84 filings, 12,013 pages, 65 pages with no text.
- Measured ink on those 65 pages (rendered, share of dark pixels): 22 under 0.1% (blank),
  6 between 0.1% and 2%, 37 over 2% (real content). The cut-offs are rough.
- The 37 are image-only pages in three filings: WALMART_2019_10K (26), AMCOR_2020_10K (8),
  AMERICANWATERWORKS_2021_10K (3).
- Decision: no OCR for now (37 of 12,013 pages, 0.3%). Their content cannot be retrieved.
- Revisit in SEC-05, where Docling can run OCR.
- Not checked: whether pages that do have some text also hold text inside images.

## SEC-04: page check word matching (1 Jan)

- Score: share of the evidence's unique words found on the page; repeats count once.
- Lowercased; thousands commas removed (1,577 = 1577); decimals such as 4.5 stay whole.
- The parser report now groups pages with no text by visible ink (blank, little, content).

## SEC-04: page convention result (1 Jan)

- The dataset's evidence_page_num matches our zero-based page_index with no conversion.
- Best at page n: 189 of 189 evidence items, 100% (95% Wilson CI 98.0% to 100%).
- Median word overlap: 1.0 at page n, 0.23 at n-1, 0.32 at n+1. Smallest lead of page n
  over its best neighbour: 0.15. Lowest score at page n: 0.58.
- Limit: evidence items are not independent, so the interval is probably too narrow.

## SEC-04 follow-up: what the image-only pages hold (2 Jan)

- All 37 pages over 2% ink were viewed as thumbnails: every one is a page of text.
- They are exhibits: a compensation plan (Walmart 2019), scanned plan amendments
  (Amcor 2020) and an offer letter (American Water Works 2021). No financial statements.
- The "no OCR for now" decision stands. The 6 "little" and 22 "blank" pages were not viewed.

## SEC-05: table detector, fixed before labelling (2 Jan)

- Rule: 3 or more consecutive lines, each with 2 or more numbers.
- Test: 50 pages drawn uniformly at random (seed 13), labelled by eye without seeing
  the detector's guess.
- Target: recall of at least 90%. A changed rule must be checked on fresh pages.

## SEC-05: table definition changed after the first score (2 Jan)

- Contents pages and exhibit indexes now count as tables (my decision).
- GENERALMILLS_2019_10K p114 and LOCKHEEDMARTIN_2022_10K p107 (viewer numbers): n to y.
- Made after seeing the first score: recall 15/19, precision 15/24 (rule unchanged).

## SEC-05: first table labels are invalid (2 Jan)

- Cause: pages were labelled by looking at the page after the listed viewer page.
- Both scores so far (recall 15/19 and 17/21) are void. The rule is unchanged.
- Fix: relabel all 50 from data/table_label_pages.pdf, where page N is row N of the sheet,
  so no page numbers have to be typed or matched.

## SEC-05: table detector result, after relabelling all 50 (2 Jan)

- Relabelled from the review PDF: 10 of 50 labels changed (5 y to n, 5 n to y).
- Table pages 19 of 50. Recall 18/19 = 95% (95% CI 75% to 99%).
  Precision 18/24 = 75% (95% CI 55% to 88%).
- Decision: keep the rule (3+ consecutive lines with 2+ numbers). Recall meets the 90%
  target on the point estimate; the interval does not establish it.
- The rule flags 24 of 50 pages, so roughly 48% of the corpus would go to a second parser.
- Known failure: prose with amounts and years looks like table rows.

## SEC-05: parser comparison setup (2 Jan)

- 20 table pages from the detector, one per filing (seed 13). The detector flags
  5,789 of 12,013 pages (48%).
- Docling 2.159.1 with table structure on and OCR off (the sampled pages have a text
  layer). Models are local in data/models/docling; the script runs offline.
- Timing excludes Docling's model loading, which is reported separately.
- Image-only pages are a separate OCR question, not part of the table score.

## SEC-05: pypdfium2 cell scores (2 Jan)

- My first marks were given page by page (45 y, 55 n) and judged how the text looked.
  Kept in results/cell_scores_first_pass.csv.
- At my request Claude re-scored all 20 pages, so the marks are model-assisted and
  not independent human labels.
- Cells by position in the first table: first, middle and last rows, first and last
  number columns. With two middle rows, the upper one.
- Result: 75 of 75 scored cells recoverable (25 na) on 17 pages. Cells on one page are
  not independent; treating pages as the unit, 17/17 has a 95% Wilson lower bound of 82%.
- Known failure outside the five-cell rule: in rows with blank cells the text does not
  say which column a value belongs to (seen on review page 11).
- The na pages include two detector false alarms with no table (review pages 7 and 20).

## SEC-05: parser timing (2 Jan)

- 20 table pages, 0 failures. Docling mean 2.16 s per page (bootstrap 95% CI 1.62 to 2.70,
  n=20), median 2.14, max 4.51, model load 4.2 s. pypdfium2 mean 0.01 s.
- Projected Docling run over the 5,789 flagged pages: 3.5 h (2.6 to 4.3 h); over all
  12,013 pages about 7.2 h.
- Docling cell accuracy was not scored (departs from the backlog): pypdfium2 recovered
  75 of 75 scored cells, so the 10-point gain in my rule was not possible.
- One row seen by eye (page 11 of the review file): Docling put a lone value under its
  correct year, where pypdfium2 loses the column. One case, looked at because pypdfium2
  failed on it; not a measured accuracy.

## SEC-05: parser choice (2 Jan)

- Baseline (A): pypdfium2 for all pages. My rule was a 10-point gain for Docling, which
  was not possible, and A lets the baseline pipeline be built now.
- Challenger (B): Docling on the flagged table pages, pypdfium2 elsewhere. The full B
  parse is not produced yet (about 3.5 h); only the 20 sampled pages exist.
- Test at SEC-07: same questions, chunking and models, paired difference with a bootstrap
  interval. Adopt B only if the 95% interval for the gain in recall@5 is above zero.
- Limit: page-level recall may not show table structure errors. Check answer accuracy
  on table questions too, once generation exists.
