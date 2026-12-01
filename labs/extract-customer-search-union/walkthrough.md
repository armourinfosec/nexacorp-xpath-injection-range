# EXT-02 · Customer search: union and document enumeration

**Goal:** find the payment settlement account reference stored in the CRM document.
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

1. Sign in as `leo.martins` and open **Customers → Search**. Search for `halvorsen`: the search is
   case-insensitive.
2. The application lower-cases your input and builds

   ```text
   /crm/customers/customer[contains(translate(name,'ABC…Z','abc…z'),'{q}')]
   ```

   The result list shows, for each node, a type, a name and a summary. For anything that is not a customer the
   summary is the node's text.
3. Close the call and the predicate with `')]`, add a union and re-open something harmless so the trailing `')]`
   still parses:

   ```text
   zz')] | /crm/* | /x[('a
   ```

   You now see the CRM's top-level sections by element name: `customers`, `portfolio`, `finance`,
   `integrations`, `reporting`.
4. Look inside `integrations` and include attribute nodes:

   ```text
   zz')] | /crm/integrations//@* | /x[('a
   ```

   The summary column shows the attribute values, including the settlement `account-ref` (`STL-…`, new at every
   reset). The lab is solved.

   Your input is lower-cased: literal comparisons against upper-case data would need `translate()`.
5. The patched build binds `$q` and renders only `customer` elements with allowlisted fields.
