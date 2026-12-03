"""Operations of the people service and the dataset each one runs on.

Each module keeps its mode-dependent code between ``# @region vulnerable`` / ``# @region secure`` and
``# @endregion`` markers. Everything outside the regions is shared by both modes.
"""
from __future__ import annotations

from . import (api_employees, auth_signin, directory_search, org_chart, profile_sections, rest_batch_cards,
               rest_internal_headcount, rest_site_employees, saved_searches, username_check)

# op name -> (lab id whose dataset and mode it uses, handler)
OPERATIONS = {
    "auth.signin": ("auth-employee-signin", auth_signin.signin),
    "directory.search": ("basic-employee-directory", directory_search.search),
    "profile.section": ("extract-profile-sections", profile_sections.section),
    "onboarding.requests": ("blind-username-availability", username_check.list_requests),
    "onboarding.create": ("blind-username-availability", username_check.create_request),
    "onboarding.username_available": ("blind-username-availability", username_check.username_available),
    "onboarding.activate": ("blind-username-availability", username_check.activate),
    "org.unit": ("xpath1-org-chart-traversal", org_chart.unit),
    "org.open_briefing": ("xpath1-org-chart-traversal", org_chart.open_briefing),
    "searches.list": ("second-order-saved-searches", saved_searches.list_searches),
    "searches.save": ("second-order-saved-searches", saved_searches.save),
    "searches.preview": ("second-order-saved-searches", saved_searches.preview),
    "searches.delete": ("second-order-saved-searches", saved_searches.delete),
    "searches.run_for_owner": ("second-order-saved-searches", saved_searches.run_for_owner),
    "api.employees_search": ("api-employee-lookup", api_employees.employees_search),
    # API labs (PLAN §13)
    "rest.site_employees": ("rest-site-directory-path", rest_site_employees.site_employees),
    "rest.employee_card": ("rest-batch-employee-cards", rest_batch_cards.employee_card),
    "rest.batch": ("rest-batch-employee-cards", rest_batch_cards.batch),
    "rest.internal_headcount": ("rest-internal-headcount-count", rest_internal_headcount.internal_headcount),
    "rest.briefing_open": ("rest-internal-headcount-count", rest_internal_headcount.briefing_open),
}
