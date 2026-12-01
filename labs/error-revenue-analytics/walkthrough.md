# ERR-01 · Revenue analytics: data through verbose errors

**Goal:** read the treasury facility reference stored in the CRM document.
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

1. Sign in as `leo.martins` and open **Analytics → Revenue**. Change the segment: `/analytics/revenue?segment=Gold`.
2. Try `segment='`. The report fails and the *Technical details* panel shows the JAXP error and the full
   expression:

   ```text
   javax.xml.xpath.XPathExpressionException: javax.xml.transform.TransformerException: misquoted literal... expected single quote!
       while evaluating: /crm/customers/customer[@segment=''' and @status='active']/billing/annual-value
   ```

3. Each selected node's text is converted with `Double.parseDouble`. A node whose text is not a number makes the
   conversion fail, and the error message contains the text: `NumberFormatException: For input string: "…"`.
4. Replace the result with the node you want, using a union, and keep the rest balanced:

   ```text
   x'] | //@reference | /x[@y='
   ```

   The expression is `/crm/customers/customer[@segment='x'] | //@reference | /x[@y='' and @status='active']/…`. The
   only selected node is the facility's `reference` attribute, its text is not a number, and the technical details
   print it (`TRF-…`, new at every reset). The lab is solved.
5. The patched build accepts only the four segment names, binds `$segment`, converts only `annual-value` elements
   and answers "Report unavailable (incident NCX-…)" without any detail.
