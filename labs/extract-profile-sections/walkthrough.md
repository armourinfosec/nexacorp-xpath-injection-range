# EXT-01 · Employee profile tabs: selecting hidden nodes and attributes

**Goal:** read the equity grant reference of Priya Natarajan, the Chief Financial Officer (E1003).
**Engine:** libxml2 2.14.6 through lxml 6.2.1, XPath 1.0.

1. Sign in as `jordan.reyes`, open Priya Natarajan's profile and switch between the Contact, Employment and Skills
   tabs: `/employees/E1003?section=contact`.
2. Each tab is "the children of the element with the same name":

   ```text
   /directory/employee[@id='E1003']/{section}/*
   ```

   Your input is a **location step**, not a string. No quotes are involved.
3. `section=*` selects the children of every child element. The rows now include `base`, `bonus-target` and an
   empty `equity`: there is a `compensation` section the tabs never show.
4. `section=compensation` lists base salary, bonus target and `equity`, which has no text: its data is in
   attributes. Attributes are not children, and the application appends `/*` after your input. Use a union to
   absorb it:

   ```text
   /employees/E1003?section=compensation/equity/@*|x
   ```

   The expression is `…/compensation/equity/@*|x/*`: the attributes `grant-ref` and `vesting` become rows. The
   grant reference (`EQ-…`, new at every reset) is on the page and the lab is solved.
5. The patched build maps the tab name to a fixed expression from an allowlist (contact, employment, skills), binds
   the employee id and never exposes compensation, HR or access data.
