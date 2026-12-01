# INJ-01 · Employee directory: revealing unlisted staff

**Goal:** make the directory show Tomasz Wierzbicki (E1199), an unlisted contractor.
**Engine:** libxml2 2.14.6 through lxml 6.2.1, XPath 1.0.

1. Sign in as `jordan.reyes` and open **People → Directory**. Search for `Reyes`, then for `Reyes'`. The second
   search fails ("We couldn't run that search."): your quote broke the query.
2. The query is

   ```text
   /directory/employee[@listed='true' and contains(name/display,'{q}')]
   ```

   Your input is inside `contains(…, '…')`, so you must close the quote **and** the parenthesis, then make the whole
   predicate true, and finally leave the trailing `')]` balanced.
3. Search for

   ```text
   x') or ('1'='1
   ```

   The predicate becomes `@listed='true' and contains(name/display,'x') or ('1'='1')`, which is true for every
   employee. Unlisted contractors and leavers appear, including Tomasz Wierzbicki, and the lab is solved.
4. On the patched build `q` is bound as `$q` and unlisted records are removed in code: the same search finds
   nobody.
