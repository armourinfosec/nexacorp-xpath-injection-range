<?php
// Test fixture for the academy's code view (not the real INJ-02 implementation).
namespace NexaCorp\Labs;

final class DepartmentLookup
{
    // @region vulnerable
    public static function vulnerable(\DOMXPath $xp, string $code): \DOMNodeList
    {
        return $xp->query("/intranet/departments/department[@code='" . $code . "' and @published='true']");
    }
    // @endregion

    // @region secure
    public static function secure(\DOMXPath $xp, string $code): \DOMNodeList
    {
        if (!preg_match('/^[A-Z]{2,8}$/', $code)) {
            throw new \InvalidArgumentException('validation');
        }
        return $xp->query("/intranet/departments/department[@code='" . $code . "' and @published='true']");
    }
    // @endregion
}
