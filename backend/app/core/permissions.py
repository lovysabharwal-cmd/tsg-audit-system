"""Permission catalogue and the default permissions of each built-in role.

Roles and their permissions live in the database and can be changed through the
/roles API; this module only seeds the defaults.
"""

PERMISSIONS: dict[str, str] = {
    "users.view": "View users",
    "users.manage": "Create, edit, activate and deactivate users",
    "roles.manage": "Configure roles and permissions",
    "regions.manage": "Manage regions",
    "clients.view": "View clients, brands and locations",
    "clients.manage": "Create and edit clients, brands and locations",
    "templates.view": "View audit templates",
    "templates.manage": "Build, edit and publish audit templates",
    "audits.view_all": "View every audit",
    "audits.assign": "Create and edit audit assignments",
    "audits.monitor": "Live monitoring of audits",
    "audits.execute": "Conduct assigned audits (field auditor)",
    "audits.review": "Review submitted audits, comment, edit AI findings",
    "audits.approve": "Approve, reject, return and reopen audits",
    "reports.view": "View and download reports",
    "reports.manage": "Generate, regenerate, edit and share reports",
    "analytics.view": "View analytics dashboards",
    "data.export": "Export audit data",
    "activity.view": "View the system activity log",
}

ALL = set(PERMISSIONS)

DEFAULT_ROLES: dict[str, dict] = {
    "super_admin": {"name": "Super Admin", "permissions": ALL},
    "admin": {"name": "Admin", "permissions": ALL - {"roles.manage", "audits.execute"}},
    "audit_manager": {
        "name": "Audit Manager",
        "permissions": {
            "users.view", "clients.view", "templates.view", "templates.manage", "audits.view_all",
            "audits.assign", "audits.monitor", "reports.view", "analytics.view", "data.export",
        },
    },
    "reviewer": {
        "name": "Reviewer",
        "permissions": {
            "users.view", "clients.view", "templates.view", "audits.view_all", "audits.monitor",
            "audits.review", "audits.approve", "reports.view", "reports.manage", "analytics.view",
        },
    },
    # Client admins are scoped to their own client's data in the query layer.
    "client_admin": {
        "name": "Client Admin",
        "permissions": {"clients.view", "reports.view", "analytics.view"},
    },
    # Auditors see only audits assigned to them.
    "auditor": {"name": "Auditor", "permissions": {"audits.execute"}},
}
