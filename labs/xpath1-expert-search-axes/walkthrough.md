# XP-02 · Document expert search: axes past a denylist

**Goal:** unlock the legal-hold archive LH-2026-03 at `/documents/archives/LH-2026-03` with its passphrase.
**Engine:** PHP 8.4.27 DOMXPath on libxml2 2.9.14, XPath 1.0.

1. Sign in as `jordan.reyes` and open **Documents → Expert search**. The documented example
   `type='policy' and version >= 2` lists the matching policies.
2. Your filter becomes a predicate:

   ```text
   /registry/document[@classification!='restricted'][{filter}]
   ```

   To stop people reading other records, the developer rejects any filter containing `/`, `|`, `document(` or
   `doc(` (the last two are XSLT and XPath 2.0 functions; XPath 1.0 has neither).
3. `type='policy' and 'a'='b'` empties the list: you have an oracle.
4. You cannot write a path, but an **axis** moves without `/`. Archives come after the documents in the registry, so
   from any document `following::archive[@id='LH-2026-03']` selects the archive, and a nested predicate tests its
   attributes. A non-empty node-set is true:

   ```text
   type='policy' and following::archive[@id='LH-2026-03' and starts-with(@passphrase,'k')]
   ```

5. Extract the 8-character passphrase (alphabet `abcdefghijkmnpqrstuvwxyz23456789`) with the index trick, still
   without a slash:

   ```text
   type='policy' and following::archive[@id='LH-2026-03' and string-length(substring-before('abcdefghijkmnpqrstuvwxyz23456789', substring(@passphrase,1,1))) < 16]
   ```

6. Open `/documents/archives/LH-2026-03` and enter the passphrase: the archive's contents are listed and the lab is
   solved. The form allows 10 attempts per 5 minutes.
7. The patched build does not accept query-language fragments: it parses a small query language (field, operator,
   literal, `and`/`or`, parentheses, `contains`/`starts-with`) and builds the XPath from fixed fragments with
   `DOMXPath::quote()` literals. `following::` is not a field, so the filter is refused.
