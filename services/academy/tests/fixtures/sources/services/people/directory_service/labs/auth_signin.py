"""Test fixture for the academy's code view (not the real AUTH-01 implementation)."""
import hashlib


# @region vulnerable
def vulnerable_signin(identity, username, password):
    digest = hashlib.sha256(password.encode()).hexdigest()
    expression = ("/identity/accounts/account[username='" + username + "' and password-hash='" + digest
                  + "' and @status='active']")
    found = identity.xpath(expression)
    return found[0] if found else None
# @endregion


# @region secure
def secure_signin(identity, username, password):
    found = identity.xpath("/identity/accounts/account[username=$u and @status='active']", u=username)
    return found[0] if found else None
# @endregion
