# SO-01 · Saved searches: second-order injection on the dashboard

**Goal:** make your dashboard's saved-search widget show the legal-hold leaver Callum Rhodes (E0871).
**Engine:** libxml2 2.14.6 through lxml 6.2.1, XPath 1.0.

1. Sign in as `jordan.reyes` and open **People → Saved searches**. Save a search with a department and a keyword.
   The save form's preview is safe: putting a quote in the keyword changes nothing on this page.
2. Open **Home** (`/dashboard`). The widget *Your saved searches* runs every saved search when the page loads, with
   code written by another team:

   ```text
   /directory/employee[@listed='true' and department/@ref='{department}' and contains(name/display,'{keyword}')]
   ```

3. Save a search (department Finance) with the keyword

   ```text
   zz') or (@status='leaver
   ```

   Nothing happens on the save page. Open the dashboard: the predicate is now
   `… and contains(name/display,'zz') or (@status='leaver')`, the widget lists leavers kept under legal hold,
   including Callum Rhodes, and the lab is solved. The dashboard request itself carried no input: the payload came
   from storage.
4. In the patched build the widget uses the same bound expression as the preview (`$dept`, `$k`).
