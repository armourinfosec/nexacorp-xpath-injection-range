# AUTH-01 · Employee sign-in: bypassing an XPath credential check

**Goal:** sign in to NexaCorp Portal as Amelia Hart (Director of People Operations) without her password.
**Engine:** libxml2 2.14.6 through lxml 6.2.1, XPath 1.0.

## 1. Look at the feature

Open `http://127.0.0.1:8780/login`. Sign in once as `jordan.reyes` with the lab password, then sign out. The
employee directory shows that Amelia's username is `amelia.hart`.

Try a username containing a single quote, for example `amelia.hart'`, with any password. The answer is the same
"Incorrect username or password." as for a wrong password: this form gives nothing away. The dashboard's
*XPath expression built* section (Beginner labs only) shows what your input produced:

```text
/identity/accounts/account[username='amelia.hart'' and password-hash='…' and @status='active']
```

The password is hashed before it is inserted, so only the username can change the structure of the query.

## 2. Why the classic payload fails

`' or '1'='1` gives

```text
[username='' or '1'='1' and password-hash='…' and @status='active']
```

In XPath 1.0 `and` binds tighter than `or`, so this reads `username='' or ('1'='1' and password-hash='…' and …)`.
The right-hand side still needs the right password hash: nothing is selected.

## 3. Select Amelia's account

Make the left-hand side of the `or` true for Amelia only, and leave the rest balanced:

| Field | Value |
|---|---|
| Username | `amelia.hart' or 'a'='b` |
| Password | anything |

The expression becomes `[username='amelia.hart' or 'a'='b' and password-hash='…' and @status='active']`, which is
`username='amelia.hart' or (false)`. The portal signs you in as Amelia Hart and the lab is solved.

`' or 1=1 or 'a'='b` would select every account and sign you in as the first one in document order (the chief
executive): a bypass, but not the one this lab asks for.

## 4. Check the patched build

Press *Run against the patched build*, reset the lab and send the same username. The secure code evaluates
`/identity/accounts/account[username=$u and @status='active']` with the username bound as a variable, then
compares the password hash in Python: your input is just a string that matches no account.
