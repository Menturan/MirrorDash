# SPDX-License-Identifier: AGPL-3.0-only
"""The schema of the Settings tab's form: the settings every module inherits ("globals")."""

from mirrordash_core.dates import DATE_FORMATS
from mirrordash_core.features.power.privacy import CARDS_OVER_PHOTO, SCREEN_SCALES


async def get_globals_schema() -> dict:
    """Return the JSON schema defining global configuration settings."""
    import babel  # here, not at the top: its locale data is only needed by the admin page
    lang_list = sorted(((code, name) for code, name in babel.Locale('en').languages.items() if len(code) == 2),
                       key=lambda x: x[1])
    enum_codes = [code for code, name in lang_list]
    enum_titles = [name for code, name in lang_list]

    return {
        "title": "Global settings",
        "description": "System-wide preferences inherited by all modules.",
        "properties": {
            "language": {
                "type": "string",
                "default": "en",
                "enum": enum_codes,
                "enum_titles": enum_titles,
                "title": "System language",
                "description": "The language on the mirror.",
                "help": "English is used where a translation is missing."
            },
            "timezone": {
                "type": "string",
                "default": "Europe/Stockholm",
                "title": "Timezone",
                "description": "System timezone (e.g. Europe/Stockholm, America/New_York)."
            },
            "time_format": {
                "type": "string",
                "default": "24h",
                "enum": ["24h", "12h"],
                "enum_titles": ["24-hour", "12-hour (AM/PM)"],
                "title": "Clock time format",
                "description": "Global standard for clocks and times."
            },
            "date_format": {
                "type": "string",
                "default": "auto",
                "enum": list(DATE_FORMATS),
                "enum_titles": list(DATE_FORMATS.values()),
                "title": "Date format",
                "description": "How dates are written.",
                "help": "The words are in the mirror's language; this picks the order and style. The browser's own date picker follows the phone's or computer's language."
            },
            "temperature_unit": {
                "type": "string",
                "default": "C",
                "enum": ["C", "F"],
                "enum_titles": ["Celsius (°C)", "Fahrenheit (°F)"],
                "title": "Temperature unit",
                "description": "Unit for thermometer and weather readouts."
            },
            "distance_unit": {
                "type": "string",
                "default": "km",
                "enum": ["km", "miles"],
                "enum_titles": ["Kilometres", "Miles"],
                "title": "Distance unit",
                "description": "Unit for travel, range, and maps."
            },
            "latitude": {
                "type": "number",
                "default": 59.3293,
                "title": "Decimal latitude",
                "description": "Latitude coordinates for weather/astronomy."
            },
            "longitude": {
                "type": "number",
                "default": 18.0686,
                "title": "Decimal longitude",
                "description": "Longitude coordinates for weather/astronomy."
            },
            "screen_scale": {
                "type": "integer",
                "default": 100,
                "enum": list(SCREEN_SCALES),
                "enum_titles": [f"{scale} %" for scale in SCREEN_SCALES],
                "title": "Screen scale",
                "description": "Everything on the mirror larger or smaller.",
                "help": "Like display scaling on a computer: the modules and the notices at the screen edges. The screen padding stays as set."
            },
            "cards_over_photo": {
                "type": "string",
                "default": "see_through",
                "enum": list(CARDS_OVER_PHOTO),
                "enum_titles": ["See-through, the text shadowed", "A soft dark glow", "Half dark", "Dark, as without a photo"],
                "title": "Modules over a background photo",
                "description": "How modules look over a photo in Background.",
                "help": "How the modules look while a module (a photo) is in the Background position. Without one, a module's card is always dark, so cards that overlap cover each other."
            },
            "privacy_shows": {
                "type": "string",
                "default": "monogram",
                "enum": ["monogram", "nothing"],
                "enum_titles": ["The MirrorDash monogram", "Nothing: just the mirror"],
                "title": "Privacy mode without modules",
                "description": "What privacy mode shows when no module is marked for it.",
                "help": "What the screen shows in privacy mode when no module is marked Show in privacy mode. Turn privacy mode on below, with the button or from Home Assistant."
            },
            "safe_margin": {
                "type": "object",
                "title": "Screen padding (safe margins)",
                "description": "Safe margin padding (in px) from physical screen edges.",
                "properties": {
                    "top": {
                        "type": "integer",
                        "default": 60,
                        "title": "Top margin (px)",
                        "description": "Top padding in pixels."
                    },
                    "bottom": {
                        "type": "integer",
                        "default": 60,
                        "title": "Bottom margin (px)",
                        "description": "Bottom padding in pixels."
                    },
                    "left": {
                        "type": "integer",
                        "default": 60,
                        "title": "Left margin (px)",
                        "description": "Left padding in pixels."
                    },
                    "right": {
                        "type": "integer",
                        "default": 60,
                        "title": "Right margin (px)",
                        "description": "Right padding in pixels."
                    }
                }
            }
        }
    }
