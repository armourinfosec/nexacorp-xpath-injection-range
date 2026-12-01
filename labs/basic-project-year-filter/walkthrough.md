# INJ-03 · Project portfolio: numeric filter injection

**Goal:** make the project portfolio list the restricted Project Halcyon (PRJ-2026-031).
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

1. Sign in as `jordan.reyes` and open **Projects**. Change the fiscal year and watch the address bar:
   `/projects?year=2026&status=all`.
2. The filter builds

   ```text
   /crm/portfolio/project[@classification='internal' and @fiscal-year={year}]
   ```

   The year is a number and is **not** quoted, so there is no quote to close.
3. Open `/projects?status=all&year=2026%20or%201=1`. The predicate becomes
   `(… and @fiscal-year=2026) or 1=1`, which is true for every project, including the restricted ones. Project
   Halcyon is listed and the lab is solved.
4. The patched build parses the year as an integer (2018–2030), binds it as `$year`, and removes restricted projects
   in code unless you are an executive.
