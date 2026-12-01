// Test fixture for the academy's code view (not the real AUTH-02 implementation).
package com.nexacorp.crm.labs;

public final class CustomerSignIn {
    // @region vulnerable
    static Object vulnerable(javax.xml.xpath.XPath xpath, Object doc, String email) throws Exception {
        String expression = "/crm/portal-accounts/account[contact-email='" + email + "']";
        return xpath.evaluate(expression, doc, javax.xml.xpath.XPathConstants.NODESET);
    }
    // @endregion

    // @region secure
    static Object secure(javax.xml.xpath.XPath xpath, Object doc, String email) throws Exception {
        xpath.setXPathVariableResolver(name -> email);
        return xpath.evaluate("/crm/portal-accounts/account[contact-email=$email]", doc,
                javax.xml.xpath.XPathConstants.NODESET);
    }
    // @endregion
}
