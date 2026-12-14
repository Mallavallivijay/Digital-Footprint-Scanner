"""Phone number analysis (offline, via Google's libphonenumber port)."""
from __future__ import annotations

from urllib.parse import quote_plus

import phonenumbers
from phonenumbers import carrier, geocoder, timezone
from phonenumbers.phonenumberutil import NumberParseException, number_type

from ..common import finding, links
from . import registrations

MODULE = "phone"

TYPES = {0: "fixed line", 1: "mobile", 2: "fixed line or mobile", 3: "toll free", 4: "premium rate",
         5: "shared cost", 6: "VoIP", 7: "personal number", 8: "pager", 9: "UAN", 10: "voicemail"}


def formats(req) -> list[str]:
    """Return common written forms of the number (used by search module)."""
    try:
        n = phonenumbers.parse(req.phone, req.phone_region or None)
    except NumberParseException:
        return [req.phone]
    e164 = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)
    intl = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    nat = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.NATIONAL)
    return list(dict.fromkeys([e164, intl, str(n.national_number), nat]))


async def run(req):
    if not req.phone:
        return
    try:
        n = phonenumbers.parse(req.phone, req.phone_region or None)
    except NumberParseException as e:
        yield finding("phone", "info", "Could not parse phone number",
                      f"{e}. Include the country code, e.g. +<country code><number>.", source="libphonenumber")
        return
    valid = phonenumbers.is_valid_number(n)
    region = geocoder.description_for_number(n, "en") or phonenumbers.region_code_for_number(n)
    carr = carrier.name_for_number(n, "en") or "unknown"
    kind = TYPES.get(number_type(n), "unknown")
    tz = ", ".join(timezone.time_zones_for_number(n))
    yield finding("phone", "info",
                  f"Number {phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL)}"
                  + ("" if valid else " (not a valid number)"),
                  f"Anyone with this number can derive — Region: {region}; original carrier: {carr}; "
                  f"type: {kind}; time zone: {tz}.",
                  source="libphonenumber",
                  recommendation="Caller-ID apps (Truecaller, Sync.me, Hiya) often show your name to strangers; "
                                 "check and unlist your number from them.")
    e164 = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)
    if valid:
        async for ev in registrations.check_phone(MODULE, n.country_code, str(n.national_number), e164):
            if ev["event"] == "finding":
                ev["finding"]["category"] = "phone"
            yield ev
    yield links("Phone — manual checks", [
        ("Truecaller unlisting", "https://www.truecaller.com/unlisting"),
        ("Sync.me removal", "https://sync.me/optout/"),
        ("Google: number in quotes", "https://www.google.com/search?q=" + quote_plus(f'"{e164}" OR "{n.national_number}"')),
        ("WhatsApp: check your profile photo/about privacy", "https://faq.whatsapp.com/3307102709559968"),
    ])
