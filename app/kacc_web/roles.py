"""What each role may open and change.

This follows the module rights people have in KAcc today (BUSINESS_RULES.md W11): the stock role can
look at customers but not change them, and the sales counter has no product module at all. Everyone in KAcc
can make sales bills and enter purchase bills. The stock role and the sales counter have no billing notes
and no sales totals. The stock role does have the purchase reports.
"""
EVERYONE = {"owner", "accounting", "office", "stock", "sales", "readonly"}
OFFICE = {"owner", "accounting", "office"}

VIEW = {
    "sales": EVERYONE,
    "purchases": EVERYONE,
    "billing": OFFICE | {"readonly"},
    "sales_reports": OFFICE | {"readonly"},
    "purchase_reports": OFFICE | {"readonly", "stock"},
    "products": EVERYONE - {"sales"},
    "categories": EVERYONE - {"sales"},
    "customers": EVERYONE,
    "suppliers": EVERYONE,
    "users": {"owner"},
}
EDIT = {
    "sales": EVERYONE - {"readonly"},
    "purchases": EVERYONE - {"readonly"},
    "billing": OFFICE,
    "products": OFFICE | {"stock"},
    "categories": OFFICE | {"stock"},
    "customers": OFFICE | {"sales"},
    "suppliers": OFFICE | {"stock", "sales"},
    "users": {"owner"},
}


def allowed(rights: dict[str, set[str]], role: str) -> list[str]:
    return [area for area, roles in rights.items() if role in roles]
