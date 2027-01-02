# NOW LMS memory profile · #265

## Priorities 1–4: 69c2cba → 6882e66

Same host and methodology as the previous run: Linux, 944 MiB RAM with swap, one CPU, same `test.lock`
environment (Python 3.14.11, gunicorn 26.2.0, Flask 3.1.3, WeasyPrint 70.0, SQLAlchemy 2.0.52, Pillow 13.0.0),
same synthetic dataset (2,000 active enrollments, an evaluation, a horizontal certificate, a receipt and a private
8 MiB file), same profiler and Gunicorn tree (preload, two gthread workers with two threads each, one shared PDF
slot, SQLite file, NullCache, private Unix socket). Three interleaved pairs (baseline, after, baseline, after,
baseline, after); the table reports the per-phase median of the three runs on each side. All requests met status
and payload checks.

### Results

MiB, before → after (signed change and percentage), median of three interleaved runs. PSS apportions shared
pages; PSS + SwapPss includes proportional swapped pages so the application is not credited for kernel eviction;
RSS double counts shared pages. Max latency is the slowest request in each phase, in milliseconds.

| Phase | Settled RSS | Settled PSS | Settled PSS + swap | Peak RSS | Peak PSS | Peak PSS + swap | Max ms |
|---|---|---|---|---|---|---|---|
| boot | 281.9 → 254.8 (-27.1, -9.6%) | 107.1 → 102.1 (-5.1, -4.7%) | 111.0 → 102.2 (-8.7, -7.9%) | 281.9 → 254.8 (-27.1, -9.6%) | 107.1 → 102.1 (-5.1, -4.7%) | 111.0 → 102.2 (-8.7, -7.9%) | 8380.0 → 4036.0 |
| orm | 196.8 → 222.8 (+26.0, +13.2%) | 85.2 → 98.0 (+12.8, +15.0%) | 122.9 → 111.6 (-11.3, -9.2%) | 283.3 → 252.6 (-30.6, -10.8%) | 116.9 → 109.0 (-8.0, -6.8%) | 123.2 → 111.9 (-11.4, -9.2%) | 281.2 → 223.6 |
| login | 146.0 → 54.4 (-91.6, -62.7%) | 73.7 → 33.0 (-40.7, -55.2%) | 130.9 → 120.6 (-10.3, -7.9%) | 223.5 → 258.7 (+35.2, +15.7%) | 133.0 → 147.9 (+14.9, +11.2%) | 190.4 → 179.9 (-10.5, -5.5%) | 831.7 → 4389.2 |
| catalog | 55.2 → 51.1 (-4.1, -7.4%) | 34.4 → 41.6 (+7.3, +21.2%) | 147.7 → 133.3 (-14.3, -9.7%) | 162.2 → 65.0 (-97.2, -59.9%) | 87.0 → 42.6 (-44.3, -51.0%) | 151.9 → 133.3 (-18.6, -12.2%) | 3770.1 → 1182.5 |
| course | 67.8 → 64.7 (-3.0, -4.5%) | 47.5 → 49.5 (+1.9, +4.0%) | 163.2 → 141.5 (-21.7, -13.3%) | 67.8 → 64.7 (-3.0, -4.5%) | 47.7 → 49.5 (+1.7, +3.6%) | 164.1 → 141.5 (-22.7, -13.8%) | 1335.4 → 926.9 |
| quiz | 86.8 → 51.3 (-35.5, -40.9%) | 64.1 → 40.2 (-23.8, -37.2%) | 164.9 → 151.5 (-13.3, -8.1%) | 87.3 → 74.1 (-13.2, -15.1%) | 66.6 → 52.6 (-14.0, -21.0%) | 164.9 → 151.5 (-13.3, -8.1%) | 1690.9 → 4472.8 |
| first_pdf | 28.0 → 27.1 (-0.9, -3.2%) | 19.6 → 19.7 (+0.1, +0.6%) | 161.4 → 145.3 (-16.1, -10.0%) | 94.8 → 91.5 (-3.3, -3.5%) | 76.0 → 74.8 (-1.2, -1.6%) | 212.5 → 197.9 (-14.6, -6.9%) | 6647.9 → 7274.5 |
| repeat | 25.9 → 25.4 (-0.5, -1.9%) | 19.4 → 19.2 (-0.2, -1.2%) | 161.0 → 145.8 (-15.2, -9.4%) | 91.9 → 93.2 (+1.3, +1.5%) | 76.9 → 80.4 (+3.5, +4.6%) | 217.4 → 203.0 (-14.4, -6.6%) | 8629.8 → 7536.2 |
| parallel | 27.5 → 26.9 (-0.6, -2.2%) | 19.3 → 19.3 (+0.0, +0.0%) | 161.9 → 146.0 (-15.8, -9.8%) | 103.0 → 101.5 (-1.4, -1.4%) | 85.6 → 87.1 (+1.5, +1.8%) | 219.4 → 205.7 (-13.7, -6.3%) | 22691.8 → 20134.3 |
| receipt | 26.0 → 25.3 (-0.6, -2.4%) | 19.5 → 19.0 (-0.5, -2.6%) | 162.5 → 147.3 (-15.2, -9.4%) | 72.2 → 82.8 (+10.6, +14.7%) | 61.2 → 62.7 (+1.5, +2.5%) | 214.8 → 197.4 (-17.4, -8.1%) | 6568.0 → 7690.9 |
| admin | 36.4 → 33.8 (-2.6, -7.2%) | 29.3 → 26.9 (-2.3, -8.0%) | 167.2 → 150.5 (-16.7, -10.0%) | 101.1 → 94.6 (-6.5, -6.4%) | 93.4 → 88.0 (-5.4, -5.8%) | 230.2 → 214.0 (-16.2, -7.0%) | 1448.9 → 2597.9 |
| attachment | 42.2 → 35.6 (-6.6, -15.6%) | 34.8 → 28.8 (-6.0, -17.2%) | 168.5 → 150.1 (-18.4, -10.9%) | 42.4 → 37.1 (-5.3, -12.5%) | 35.0 → 30.4 (-4.6, -13.2%) | 168.5 → 152.0 (-16.5, -9.8%) | 1042.1 → 1018.3 |
| roster | 48.8 → 45.5 (-3.4, -6.9%) | 37.7 → 35.2 (-2.5, -6.6%) | 170.1 → 153.3 (-16.7, -9.8%) | 48.8 → 45.5 (-3.4, -6.9%) | 38.4 → 38.2 (-0.3, -0.7%) | 170.8 → 154.5 (-16.3, -9.5%) | 952.4 → 1792.9 |

Settled PSS + swap improved in 13 of 13 phases, between -7.9% and -13.3%. Peak PSS + swap improved in every phase
as well, and the highest peak of the run (`admin`) dropped from 230.2 to 214.0 MiB. Boot settled RSS dropped
281.9 → 254.8 MiB (-9.6%) and boot readiness from 8.4 s to 4.0 s. Settled RSS alone is not a reliable signal on
this host: it double counts shared pages and moves with kernel eviction, which is why the swapped share is
included.

Latency is mixed: 7 phases faster and 6 slower. The slower ones (`login`, `quiz`, `first_pdf`, `receipt`,
`admin`, `roster`) are CPU-bound or dominated by password hashing and PDF rendering on a single core with swap
pressure; the faster ones are `boot`, `orm`, `catalog`, `course`, `repeat`, `parallel` and `attachment`. These
are single-host samples, not percentiles, and they are insufficient to predict production latency.

### What changed in this run

- `flask_weasyprint` removed because it was unused; `weasyprint` stays isolated in `now_lms/pdf_worker.py`.
- `requests` is imported lazily by the PayPal views, so `import now_lms` no longer loads `requests`, `urllib3`
  or `charset_normalizer`.
- `now_lms/alembic_facade.py` defers `flask_alembic`, `alembic`, `mako` and `pygments` until a migration or
  `flask db` actually runs.
- Resource limits: default `MAX_CONTENT_LENGTH` of 128 MiB with `NOW_LMS_MAX_CONTENT_LENGTH`, and
  `NOW_LMS_DB_POOL_RECYCLE` (1800 s) for PostgreSQL/MySQL.
- Column projections and SQL aggregates in messages, instructor views, programs, `my_courses` and
  `now_lms/db/tools.py`; VTT reads bounded to 5 MiB; certificate QR responses streamed instead of duplicated.
- Bytecode is precompiled in the Docker image so workers do not recompile modules at start.

### Reproduction

```sh
python -m pip install --require-hashes -r test.lock
root=$PWD
scratch=$(mktemp -d)
git worktree add --detach "$scratch/baseline" 69c2cba
for i in 1 2 3; do
    (cd "$scratch/baseline" && python "$root/dev/profile_memory.py" --pdf "$scratch/baseline_$i.pdf" > "$scratch/baseline_$i.json")
    (cd "$root" && python "$root/dev/profile_memory.py" --pdf "$scratch/after_$i.pdf" > "$scratch/after_$i.json")
done
git worktree remove "$scratch/baseline"
```

Run the `after` side from the revision containing this report. `dev/memory/results.json` keeps the two historical
records and appends six new ones, each tagged with `label` (`baseline` or `after`) and `run` (1–3).

---

## Previous run: ab6e348 → 6e5e606 (v2.1.0)

Gunicorn tree on Linux, 944 MiB RAM with swap. One paired run of ab6e348 and 6e5e606 using the same test.lock and the attached profiler on both checkouts. The synthetic dataset includes 2,000 active enrollments, an evaluation, a horizontal certificate, a receipt and a private 8 MiB file. No production data or services. SQLite file, NullCache, private Unix socket, preload, two gthread workers with two threads each, one shared PDF slot. The disposable app disables CSRF for scripted login only.

## Results

MiB, before → after (signed change and percentage). PSS apportions shared pages. PSS + SwapPss includes proportional swapped pages to avoid crediting the application for kernel eviction. RSS double counts shared pages. Max latency is the slowest request in each phase, in milliseconds. All requests met status and payload checks.

| Phase | Settled RSS | Settled PSS | Settled PSS + swap | Peak RSS | Peak PSS | Peak PSS + swap | Max ms |
|---|---|---|---|---|---|---|---|
| boot | 318.6 → 318.0 (-0.6, -0.2%) | 123.7 → 125.5 (+1.8, +1.5%) | 123.7 → 125.5 (+1.8, +1.5%) | 318.6 → 318.0 (-0.6, -0.2%) | 123.7 → 125.5 (+1.8, +1.5%) | 123.7 → 125.5 (+1.8, +1.5%) | 2850 → 3880 |
| orm | 328.8 → 322.6 (-6.2, -1.9%) | 148.0 → 135.8 (-12.2, -8.2%) | 148.0 → 135.8 (-12.2, -8.2%) | 328.8 → 322.6 (-6.2, -1.9%) | 148.0 → 135.8 (-12.2, -8.2%) | 148.0 → 135.8 (-12.2, -8.2%) | 533.9 → 77.1 |
| login | 329.8 → 328.8 (-1.0, -0.3%) | 151.7 → 151.4 (-0.3, -0.2%) | 151.7 → 151.4 (-0.3, -0.2%) | 393.3 → 391.9 (-1.4, -0.3%) | 213.3 → 211.0 (-2.3, -1.1%) | 213.3 → 211.0 (-2.3, -1.1%) | 510.6 → 510.4 |
| catalog | 332.6 → 332.2 (-0.4, -0.1%) | 157.1 → 161.5 (+4.4, +2.8%) | 157.1 → 161.5 (+4.4, +2.8%) | 332.6 → 332.2 (-0.4, -0.1%) | 157.1 → 161.5 (+4.4, +2.8%) | 157.1 → 161.5 (+4.4, +2.8%) | 201.3 → 223.1 |
| course | 347.4 → 336.5 (-11.0, -3.2%) | 191.0 → 172.6 (-18.4, -9.6%) | 191.0 → 172.6 (-18.5, -9.7%) | 347.5 → 336.5 (-11.0, -3.2%) | 191.0 → 172.6 (-18.4, -9.6%) | 191.0 → 172.6 (-18.5, -9.7%) | 928.3 → 323.3 |
| quiz | 292.7 → 337.2 (+44.4, +15.2%) | 162.2 → 174.2 (+12.0, +7.4%) | 191.8 → 174.2 (-17.6, -9.2%) | 347.5 → 337.2 (-10.3, -3.0%) | 191.1 → 174.2 (-16.9, -8.9%) | 191.8 → 174.2 (-17.6, -9.2%) | 389.0 → 91.3 |
| first_pdf | 332.5 → 333.7 (+1.2, +0.4%) | 205.7 → 171.5 (-34.2, -16.6%) | 234.9 → 171.5 (-63.4, -27.0%) | 332.5 → 397.2 (+64.8, +19.5%) | 205.7 → 223.3 (+17.6, +8.5%) | 234.9 → 223.3 (-11.7, -5.0%) | 2434.9 → 2275.1 |
| repeat | 375.7 → 329.9 (-45.8, -12.2%) | 239.4 → 168.9 (-70.5, -29.4%) | 268.2 → 168.9 (-99.3, -37.0%) | 375.7 → 396.5 (+20.8, +5.5%) | 239.4 → 223.9 (-15.5, -6.5%) | 268.2 → 223.9 (-44.3, -16.5%) | 1585.5 → 1910.0 |
| parallel | 256.4 → 323.9 (+67.5, +26.3%) | 182.9 → 166.4 (-16.4, -9.0%) | 261.9 → 166.5 (-95.4, -36.4%) | 377.1 → 392.9 (+15.8, +4.2%) | 241.1 → 220.4 (-20.7, -8.6%) | 269.9 → 220.4 (-49.4, -18.3%) | 1812.8 → 9298.3 |
| receipt | 258.3 → 325.5 (+67.1, +26.0%) | 185.1 → 168.1 (-17.0, -9.2%) | 264.0 → 168.1 (-95.9, -36.3%) | 258.3 → 387.3 (+129.0, +49.9%) | 185.1 → 218.4 (+33.3, +18.0%) | 264.0 → 218.4 (-45.6, -17.3%) | 282.5 → 2000.9 |
| admin | 226.5 → 327.0 (+100.4, +44.3%) | 159.9 → 170.2 (+10.3, +6.4%) | 264.4 → 170.2 (-94.2, -35.6%) | 293.7 → 390.9 (+97.1, +33.1%) | 223.4 → 233.2 (+9.8, +4.4%) | 328.1 → 233.3 (-94.8, -28.9%) | 546.9 → 453.6 |
| attachment | 227.1 → 327.2 (+100.1, +44.1%) | 160.5 → 170.9 (+10.4, +6.5%) | 264.6 → 171.0 (-93.7, -35.4%) | 227.1 → 327.2 (+100.1, +44.1%) | 160.5 → 170.9 (+10.4, +6.5%) | 264.6 → 171.0 (-93.7, -35.4%) | 41.0 → 43.6 |
| roster | 235.3 → 329.4 (+94.1, +40.0%) | 169.0 → 173.7 (+4.8, +2.8%) | 271.6 → 173.8 (-97.9, -36.0%) | 243.5 → 329.4 (+85.9, +35.3%) | 177.2 → 173.7 (-3.4, -1.9%) | 279.8 → 173.8 (-106.1, -37.9%) | 606.6 → 141.4 |

After four simultaneous downloads the application retained 95.4 MiB less including swap. The baseline had 79 MiB swapped at that point, which helps explain why summed resident RSS rose while proportional footprint fell. The peak across all phases including administrator login dropped from 328.1 to 233.3 MiB including swap. Cold render peak resident PSS increased. These are samples under memory pressure, sensitive to scheduling and sharing. They are insufficient to predict production percentiles.

The default single slot serialized the burst. The last response took 9.3 s vs 1.8 s. A second slot may reduce queueing but needs another renderer's headroom. No persistent renderer or cross-user PDF cache was introduced. All three PDF routes keep authorization and template context in Flask, stream a temporary file and discard the interpreter. Only data URLs, public static assets and the document QR are resolved. Migrate remote artwork to public static assets. In the paired run both PDFs rendered as one page, with matching 480 px previews including title, learner, course and date. At 5× resolution PDFium and ZXing decoded the same QR target on both builds, http://campus.example.org/certificate/view/01JRAM00000000000000000001.

A separate tracemalloc pass on the original workload (before adding the attachment) measured Python allocations in the web interpreter at import, ORM and PDF of 73.0, 78.8 and 99.4 MiB before and 67.6, 73.4 and 73.8 MiB after. This excludes native libraries and the renderer. Deferring slugify avoids 3,204 KiB attributed to text_unidecode on startup. JWT is loaded only on relevant paths. Configuring mappers and freezing the preloaded graph lets workers share more pages. Essential SQLAlchemy and route registrations remain eager. Cache and pool limits are deployment controls, with no savings attributed to them here.

Course files already use send_from_directory. The client drains the attachment in 64 KiB chunks. The roster now fetches up to 51 records with selected user and payment fields to display 50 at a time. The comparison measures the first visible page. PDF receipts and certificates are the document exports in this workload. Administrative database backups are outside the web benchmark.

## Reproduction

Use a clean Linux checkout, Python 3.14 with the same native font and WeasyPrint libraries, and an isolated virtual environment. Run from the revision containing this report.

```sh
python -m pip install --require-hashes -r test.lock
root=$PWD
scratch=$(mktemp -d)
for ref in ab6e348 6e5e606; do
    git worktree add --detach "$scratch/$ref" "$ref"
    (
        cd "$scratch/$ref" || exit 1
        python "$root/dev/profile_memory.py" --pdf "$scratch/$ref.pdf" > "$scratch/$ref.json"
        python "$root/dev/profile_memory.py" --trace > "$scratch/$ref.trace"
    )
    git worktree remove "$scratch/$ref"
done
```

Each results.json row contains phase, settled RSS, PSS, PSS plus SwapPss, their three peaks (KiB), maximum process count and request times (ms). The status field is the ORM worker's /proc/self/status sample. The profiler reads smaps_rollup for the master and descendants every 20 ms plus sampling overhead, then 300 ms after requests complete. Boot is a readiness snapshot including that delay, without startup peak tracking. Repeated means four sequential renders. Concurrent means four clients using the same student session. The sampler and test client run outside the measured process tree.

## Small bare-metal host

Start with NOW_LMS_WORKERS=2, NOW_LMS_THREADS=2, NOW_LMS_PDF_CONCURRENCY=1, NOW_LMS_PDF_TIMEOUT=90 and the embedded Gunicorn launcher (120 s timeout). Use one Unix service account and the same private disk-backed TMPDIR across workers for locking and output. Keep nginx's upstream read timeout above the PDF deadline. Use a stable secret and Redis sessions. Leave NOW_LMS_MEMORY_CACHE=0 to avoid an extra tmpfs cache. The optional filesystem cache prunes at 128 entries, which is not a byte limit.

For PostgreSQL try NOW_LMS_DB_POOL_SIZE=2, NOW_LMS_DB_MAX_OVERFLOW=1 and NOW_LMS_DB_POOL_RECYCLE=1800 (up to six worker connections for one engine, plus master, maintenance and other processes). Budget separately for nginx, PostgreSQL, Redis, the OS and concurrent password hashing. Uploads are bounded by MAX_CONTENT_LENGTH (128 MiB by default, NOW_LMS_MAX_CONTENT_LENGTH to change it), and WebVTT subtitle files are capped at 5 MiB each. Test on staging with realistic assets, simultaneous logins and database traffic before sizing the VPS. Keep session data separate from evictable caches. This profile does not measure those services or establish a minimum host size. See `docs/setup-conf.md` for the full list of variables.
