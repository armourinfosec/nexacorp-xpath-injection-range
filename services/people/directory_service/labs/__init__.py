"""Operations of the people service and the dataset each one runs on.

Each module keeps its mode-dependent code between ``# @region vulnerable`` / ``# @region secure`` and
``# @endregion`` markers. Everything outside the regions is shared by both modes.
"""
from __future__ import annotations

from . import (api_employees, auth_signin, directory_search, gql_department_staff, gql_directory_cards,
               gql_employee_filter, gql_employee_search,
               gql_username_aliases, org_chart, profile_sections, rest_batch_cards, rest_door_badges, rest_internal_headcount,
               rest_site_employees, rest_skills_matrix, rest_team_exports, saved_searches, soap_find_employees, soap_payroll_verify, soap_team_profile,
               soap_payroll_supervisor, soap_payrun_total, soap_starter_import, username_check)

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
    # HRDirectory SOAP service (PLAN §13)
    "soap.hr_find_employees": ("soap-hr-find-employees", soap_find_employees.find_employees),
    "soap.hr_verify_employee": ("soap-hr-legacy-soapaction", soap_payroll_verify.verify_employee),
    "soap.hr_get_payslip": ("soap-hr-legacy-soapaction", soap_payroll_verify.get_payslip),
    "soap.hr_update_profile": ("soap-hr-profile-soap12", soap_team_profile.update_profile),
    "soap.hr_get_my_team": ("soap-hr-profile-soap12", soap_team_profile.get_my_team),
    # Workplace GraphQL fields (PLAN §13; mapping in services/portal/nexacorp/graphql/workplace.people.json)
    "gql.department": ("graphql-department-staff", gql_department_staff.department),
    "gql.department_staff": ("graphql-department-staff", gql_department_staff.department_staff),
    "gql.username_available": ("graphql-username-aliases", gql_username_aliases.username_available),
    "gql.activate_account": ("graphql-username-aliases", gql_username_aliases.activate_account),
    "gql.employees": ("graphql-employee-filter-json", gql_employee_filter.employees),
    "gql.open_briefing": ("graphql-employee-filter-json", gql_employee_filter.open_briefing),
    # Very Hard and Insane REST labs (PLAN §14)
    "rest.facility_doors": ("rest-vh-badge-sync-oracle", rest_door_badges.facility_doors),
    "rest.badge_check": ("rest-vh-badge-sync-oracle", rest_door_badges.badge_check),
    "rest.door_override": ("rest-vh-badge-sync-oracle", rest_door_badges.door_override),
    "rest.skills_matrix": ("rest-vh-skills-matrix-no-quotes", rest_skills_matrix.skills_matrix),
    "rest.learning_vouchers": ("rest-vh-skills-matrix-no-quotes", rest_skills_matrix.learning_vouchers),
    "rest.voucher_redeem": ("rest-vh-skills-matrix-no-quotes", rest_skills_matrix.voucher_redeem),
    "rest.team_export": ("rest-ins-payroll-export-batch", rest_team_exports.team_export),
    "rest.export_status": ("rest-ins-payroll-export-batch", rest_team_exports.export_status),
    "rest.export_release": ("rest-ins-payroll-export-batch", rest_team_exports.export_release),
    # Very Hard and Insane SOAP labs (PLAN §14): the PayrollGateway service
    "soap.payroll_payrun_total": ("soap-vh-payrun-diagnostics", soap_payrun_total.payrun_total),
    "soap.payroll_import_starters": ("soap-vh-starter-import-file", soap_starter_import.import_starters),
    "soap.payroll_open_session": ("soap-ins-payroll-supervisor", soap_payroll_supervisor.open_session),
    "soap.payroll_export_payrun": ("soap-ins-payroll-supervisor", soap_payroll_supervisor.export_payrun),
    # Very Hard and Insane GraphQL labs (PLAN §14; mapping in services/portal/nexacorp/graphql/workplace.hard-people.json)
    "gql.employee_search": ("graphql-vh-nested-employee-filter", gql_employee_search.employee_search),
    "gql.directory_card": ("graphql-ins-directory-card-tag", gql_directory_cards.directory_card),
    "gql.update_directory_card": ("graphql-ins-directory-card-tag", gql_directory_cards.update_directory_card),
    "cards.mine": ("graphql-ins-directory-card-tag", gql_directory_cards.my_card),
    "gql.board_packs": ("graphql-ins-directory-card-tag", gql_directory_cards.board_packs),
    "gql.board_pack": ("graphql-ins-directory-card-tag", gql_directory_cards.board_pack),
}
