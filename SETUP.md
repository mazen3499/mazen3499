# Setup & Deployment Guide — `mazen3499/mazen3499`

Complete post-push checklist to activate automated telemetry, self-hosted metrics, CI validation, dashboard screenshots, social preview, and optimal GitHub profile SEO.

---

## 1. Initialize & Push to GitHub (`main` branch)

If this folder is not yet connected to the `mazen3499/mazen3499` repository:

```powershell
cd "d:\mazen3499 github\mazen3499-main"
git init -b main
git remote add origin https://github.com/mazen3499/mazen3499.git
git fetch origin
# Review any remote history before pushing (use --force-with-lease only if replacing an older README-only repo)
git add .
git commit -m "feat(profile): re-architect GitHub profile with dual-theme SVGs and automated telemetry"
git push -u origin main
```

---

## 2. Enable GitHub Actions Permissions

1. Open `https://github.com/mazen3499/mazen3499/settings/actions`.
2. Under **Workflow permissions**, select **Read and write permissions**.
3. Click **Save**.

---

## 3. Optional `METRICS_TOKEN` Secret (for `lowlighter/metrics`)

Both `telemetry.yml` and `metrics.yml` work out of the box with the built-in `GITHUB_TOKEN` (public repos) — `metrics.yml` uses `${{ secrets.METRICS_TOKEN || secrets.GITHUB_TOKEN }}`. Create `METRICS_TOKEN` only if you want extended scopes (e.g., private contributions):

1. Open `https://github.com/settings/tokens/new`.
2. Token name: `METRICS_TOKEN` (set expiration per your preference).
3. Scopes:
   - `public_repo` (read public repositories)
   - `read:user` (read public profile metadata)
4. Generate and copy the token.
5. Open `https://github.com/mazen3499/mazen3499/settings/secrets/actions`.
6. Click **New repository secret** → Name: `METRICS_TOKEN` → Paste token → **Add secret**.

---

## 4. Automatic & Manual Workflow Execution

All three workflows run automatically on push without infinite loops:

1. **Validate Profile Repository** (`ci-validate.yml`) — runs on every push to `main` and PRs.
2. **Build Executive Telemetry Cards** (`telemetry.yml`) — auto-runs when `scripts/build_telemetry.py` or `.github/workflows/telemetry.yml` changes (plus weekly cron `0 6 * * 1` and `workflow_dispatch`).
3. **Update GitHub Metrics** (`metrics.yml`) — auto-runs when `.github/workflows/metrics.yml` changes (plus daily cron `0 4 * * *` and `workflow_dispatch`).

Manual re-run anytime from the **Actions** tab (`https://github.com/mazen3499/mazen3499/actions`) via **Run workflow**.

---

## 5. Swap Project Cover Cards with Real Screenshots/GIFs (Optional)

Current cover cards in `assets/projects/` are exact 16:9 (`960×540`) dark-mode SVG drop-in visuals:

- `assets/projects/nyc-coffee-bi.svg` → replace with `nyc-coffee-bi.png` (or `.gif`)
- `assets/projects/project-aegis.svg` → replace with `project-aegis.png` (or `.gif`)
- `assets/projects/healthcare-analytics.svg` → replace with `healthcare-analytics.png` (or `.gif`)

Recommended export spec: `1280×720` or `1600×900` (16:9), dark theme, `< 1.5 MB` for fast load. After adding the `.png`/`.gif` files, update the matching `src="assets/projects/..."` paths in `README.md` and run `python scripts/validate_repo.py`.

---

## 6. Upload Social Preview Banner (P4)

Export `assets/social-preview.svg` (`1280×640`) to PNG (e.g., open in browser/Figma/Inkscape and export at `1x`, `1280×640px`), then upload via:

`Settings` → `General` → `Social preview` → **Edit** → **Upload an image...**

---

## 7. Profile SEO & 3-Repo Pinning Guide (P6)

### Copy-Paste GitHub Profile Bio
```text
Data Analyst | BI & Data Engineering · Python ETL, SQL Star Schema, Power BI (DAX), DuckDB & pytest · 300K+ records | Cairo, Egypt
```

### Profile Settings
- **Location:** `Giza / Cairo, Egypt`
- **Website:** `https://www.linkedin.com/in/mazen-walid`
- **Social Links:** LinkedIn (`https://www.linkedin.com/in/mazen-walid`), Kaggle (`https://kaggle.com/mazenw`)

### Optimal 3-Repo Pin Order
1. **`nyc-coffee-shop-bi-platform`** — Flagship Lead (SQL Server Kimball Star Schema, 39 pytest/DuckDB gates, 55+ DAX)
2. **`The-Graduation-project`** — Project AEGIS (DEPI Capstone, Medallion Parquet, MySQL 8, Power BI + Tableau + Streamlit)
3. **`healthcare-admissions-analytics`** — Clinical Billing Audit ($1.28B reconciled, 37 quality checks, 11 statistical tests)

### Recommended Repository Topics
Add these topics on the featured repos for GitHub search discoverability:
- `data-analytics`, `business-intelligence`, `power-bi`, `dax`, `sql-server`, `mysql`, `duckdb`, `star-schema`, `etl-pipeline`, `parquet`, `pytest`, `python`, `tableau`, `streamlit`

---

## Local Validation Command

Before pushing edits anytime:

```powershell
python scripts/build_telemetry.py --test
python scripts/validate_repo.py
```
