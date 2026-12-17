"""Exact-name donor classifications checked against official filings.

The public contributions API lacks the filing viewer's contributor type.
Keep exceptions narrow: no fuzzy matching, guessing, or treating all unions
or associations as committees. The existing public schema calls the
committee/PAC category "pac". Add entries only after inspecting a filing's
itemized contributor type; retain the source for subsequent review.
"""

VERIFIED_TYPES = {
    "CA Teamsters Public Affairs Council": (
        "pac", "https://ethics.lacity.gov/viewdoc/140897"
    ),
    "Los Angeles League of Conservation Voters": (
        "pac", "https://ethics.lacity.gov/viewdoc/140897"
    ),
}


def verified_type(name):
    entry = VERIFIED_TYPES.get(name)
    return entry[0] if entry else None
