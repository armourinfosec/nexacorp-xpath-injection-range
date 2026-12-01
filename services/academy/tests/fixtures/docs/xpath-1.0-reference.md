# XPath 1.0 reference (test fixture)

Operators bind in this order: `or`, `and`, then comparisons. See [Remediation](remediation.md#binding).

| Function | Returns |
|:--|--:|
| `count(node-set)` | number |

```xpath
/identity/accounts/account[username='a' or 'a'='b' and password-hash='x']
```

<p style="color: red" onclick="alert(1)">Inline styles and handlers are removed.</p>
<script>alert(1)</script>
