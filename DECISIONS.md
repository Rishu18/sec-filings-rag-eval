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
