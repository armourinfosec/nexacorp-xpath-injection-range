# SO-02 · Report builder: second-order injection in scheduled runs

**Goal:** make a scheduled report run include Orion Freight Brokers Ltd (C-20602), a watch-list customer.
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

1. Sign in as `leo.martins` and open **Admin → Reports → New report**. A report has a name, a region code, a segment
   and columns. Customers on the credit watch list are always excluded.
2. Saving the definition is safe. *Run report* queues a run; the report scheduler picks it up a few seconds later
   and builds

   ```text
   /crm/customers/customer[@region='{region}' and @segment='{segment}' and not(@watchlist='true')]
   ```

3. Create a report with segment Silver and the region code

   ```text
   EMEA' or @watchlist='true' or 'a'='b
   ```

   then run it. When the run completes (the page refreshes itself), the predicate is
   `@region='EMEA' or @watchlist='true' or ('a'='b' and …)`: watch-list customers, including Orion Freight Brokers,
   are in the rows and the lab is solved.
4. In the patched build the region must be one of UKI, EMEA, NA or APAC when you save, the runner binds `$region`
   and `$segment`, and watch-list customers are removed in code.
