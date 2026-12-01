# AUTH-02 · Customer portal sign-in: beating an exactly-one-match rule

**Goal:** sign in to the customer portal as Halvorsen Maritime AS without its password.
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

## 1. Look at the feature

Open `/account/login` and sign in as `accounts@fennwick-bakeries.example` with the lab password to see a normal
customer account. Sign out again.

The e-mail field is checked only for an `@`. The application counts the matching accounts first and refuses the
sign-in unless exactly one account matches:

```text
count(/crm/portal-accounts/account[email='{email}' and password-hash='{sha256}' and @status='active']) = 1
```

## 2. The usual bypass is refused

`' or 1=1 or 'a'='b` (with any password) matches all 40 accounts, so the portal answers "We couldn't sign you in".
The rule limits the *shape* of the result. It does not stop you choosing which single account matches.

## 3. Choose exactly one account

The string value of an element is the text of all its descendants, so `contains(., 'Halvorsen')` is true only for
the account whose `<company>` is Halvorsen Maritime AS:

| Field | Value |
|---|---|
| E-mail | `nobody@example.com' or contains(., 'Halvorsen') or 'a'='b` |
| Password | anything |

Exactly one account matches, the count check passes, and you are signed in as Halvorsen Maritime. Another way is
`nobody@example.com' or position()=7 or 'a'='b`: inside the predicate, `position()` is the account's position
among its siblings, so you can step through the accounts one by one.

## 4. Check the patched build

The secure code binds `$email` with an `XPathVariableResolver` and compares the password in Java with
`MessageDigest.isEqual`; the same input matches nothing.
