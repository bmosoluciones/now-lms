# NOW LMS memory profile · #265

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

For PostgreSQL try NOW_LMS_DB_POOL_SIZE=2 and NOW_LMS_DB_MAX_OVERFLOW=1 (up to six worker connections for one engine, plus master, maintenance and other processes). Budget separately for nginx, PostgreSQL, Redis, the OS and concurrent password hashing. Test on staging with realistic assets, simultaneous logins and database traffic before sizing the VPS. Keep session data separate from evictable caches. This profile does not measure those services or establish a minimum host size.
