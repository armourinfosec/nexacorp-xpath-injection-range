# ERR-02 · Password recovery: conditional errors as an oracle

**Goal:** reset the customer portal password of Brightwater Clinics Ltd (CA-10587) with its pending recovery code.
**Engine:** JDK 21.0.13 JAXP, XPath 1.0.

## 1. No normal answer leaks anything

Open `/account/forgot`. Whatever account number (format `CA-#####`) and e-mail you send, the answer is "If those
details match an account, we've e-mailed a link to reset your password." Put a quote in the e-mail field: the
portal shows an HTTP 500 error page instead. Errors are the only difference.

```text
/crm/portal-accounts/account[number='{number}' and contact-email='{email}']
```

## 2. Make the error conditional

`count()` needs a node-set; `count('e')` fails at run time with "Can not convert #STRING to a NodeList!". XPath
1.0's `and` does not evaluate its right-hand side when the left-hand side is false, so

```text
x' or (CONDITION and count('e')) or 'a'='b
```

raises an error (HTTP 500) exactly when CONDITION is true, and returns the normal message otherwise. Check it with
`'a'='a'` and `'a'='b'`, using account number `CA-10023`.

## 3. Extract the recovery code

The pending code is at `/crm/portal-accounts/account[number='CA-10587']/recovery/@code` (8 characters from
`ABCDEFGHJKLMNPQRSTUVWXYZ23456789`). Use the index trick:

```text
x' or (string-length(substring-before('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', substring(/crm/portal-accounts/account[number='CA-10587']/recovery/@code,1,1))) < 16 and count('e')) or 'a'='b
```

JDK 21 allows at most 100 operators and 10 parenthesised groups per expression; this payload fits. About 40
requests recover the code.

## 4. Use it

Open `/account/recover`, enter `CA-10587`, the code and a new password. You are signed in as Brightwater Clinics
and the lab is solved. The form allows 10 attempts per 5 minutes.

## 5. The patched build

Both values are bound as `$number` and `$email`, and an evaluation error would give the same answer as "no
match": there is nothing left to observe.
