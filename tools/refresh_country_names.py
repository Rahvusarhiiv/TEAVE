"""Print the pinned CLDR territory data for review before packaging.

Run `python tools/refresh_country_names.py > python/teave/_country_names.tsv`
at maintenance time only. TEAVE never downloads this data at runtime.
"""

import json
import re
import xml.etree.ElementTree as ET
from urllib.request import urlopen

VERSION = "48.0.0"
CLDR_JSON = f"https://raw.githubusercontent.com/unicode-org/cldr-json/{VERSION}"
LOCALES = ("et", "fi", "lv", "ru")
NAMES_URL = f"{CLDR_JSON}/cldr-json/cldr-localenames-full/main/{{locale}}/territories.json"
REGIONS_URL = "https://raw.githubusercontent.com/unicode-org/cldr/release-48/common/validity/region.xml"
LICENSE_URL = f"{CLDR_JSON}/LICENSE"


def read(url: str) -> str:
    with urlopen(url, timeout=20) as response:
        return response.read().decode("utf-8")


def regular_regions(xml: str) -> set[str]:
    regions = ET.fromstring(xml).find("./idValidity/id[@type='region'][@idStatus='regular']")
    if regions is None or not regions.text:
        raise ValueError("Missing CLDR regular region codes")
    result = set()
    for token in regions.text.split():
        if not re.fullmatch(r"[A-Z]{2}(?:~[A-Z])?", token):
            raise ValueError(f"Unexpected CLDR region token: {token}")
        if "~" not in token:
            result.add(token)
            continue
        start, end = token.split("~")
        result.update(start[0] + chr(i) for i in range(ord(start[1]), ord(end) + 1))
    return result


def main() -> None:
    codes = regular_regions(read(REGIONS_URL))
    if len(codes) < 240:
        raise ValueError("Missing regular CLDR regions")
    translations = {}
    for locale in LOCALES:
        names = json.loads(read(NAMES_URL.format(locale=locale)))["main"][locale]["localeDisplayNames"]["territories"]
        if not codes <= names.keys():
            raise ValueError(f"Missing territory names for {locale}")
        translations[locale] = names
    print(f"# Generated from Unicode CLDR {VERSION}; do not edit by hand.")
    print(f"# Names: {NAMES_URL}\n# Region codes: {REGIONS_URL}\n# Licence: {LICENSE_URL}")
    for line in read(LICENSE_URL).strip().splitlines():
        print(f"# {line}" if line else "#")
    print("\t".join(("code", *LOCALES)))
    for code in sorted(codes):
        labels = [translations[locale][code] for locale in LOCALES]
        if any(not label or any(char in label for char in "\t\r\n") for label in labels):
            raise ValueError(f"Invalid CLDR territory name for {code}")
        print("\t".join((code, *labels)))


if __name__ == "__main__":
    main()
