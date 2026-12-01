# INJ-02 · Department lookup: selecting an unpublished department

**Goal:** make the department lookup show the unpublished Corporate Development page (CORPDEV).
**Engine:** PHP 8.4.27 DOMXPath on libxml2 2.9.14, XPath 1.0.

1. Sign in as `jordan.reyes`, open **Organisation → Departments** and look up `FIN`. The page shows one department.
2. The lookup runs

   ```text
   /intranet/departments/department[@code='{code}' and @published='true']
   ```

   and shows the **first** node it selects.
3. Try `x' or '1'='1`. You get the Executive Office, not something new: `and` binds tighter than `or`, so
   `@published='true'` still applies to the right-hand side.
4. Select by the attribute that hides the page:

   ```text
   x' or @published='false' or 'a'='b
   ```

   The predicate is `@code='x' or @published='false' or ('a'='b' and @published='true')`: the only unpublished
   department, Corporate Development, is shown and the lab is solved.
5. DOMXPath has no variable binding. The patched build keeps your input out of the expression entirely: it selects
   `/intranet/departments/department[@published='true']` and compares the code in PHP.
