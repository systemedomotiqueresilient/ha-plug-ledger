"""Constants for Plug Ledger."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "plug_ledger"
VERSION: Final = "0.2.0"
TITLE: Final = "Plug Ledger"

# Config entry data (the Home Assistant host is mandatory).
CONF_HOST_ENTITY: Final = "host_entity"
CONF_HOST_NAME: Final = "host_name"

# Options: contract and billing period.
CONF_TARIFF_TYPE: Final = "tariff_type"
CONF_PRICE_BASE: Final = "price_base"
CONF_PRICE_HP: Final = "price_hp"
CONF_PRICE_HC: Final = "price_hc"
CONF_HC_RANGES: Final = "hc_ranges"
CONF_SUBSCRIPTION: Final = "subscription"
CONF_TARIFFS: Final = "tariffs"
CONF_FROM: Final = "from"
CONF_BILLS: Final = "bills"
CONF_READING_DATE: Final = "reading_date"
CONF_INDEX_HP: Final = "index_hp"
CONF_INDEX_HC: Final = "index_hc"
CONF_CHANGE_KIND: Final = "change_kind"
CONF_EFFECT_DATE: Final = "effect_date"
CHANGE_CORRECTION: Final = "correction"
CHANGE_MODIFICATION: Final = "modification"
CHANGE_KINDS: Final = [CHANGE_CORRECTION, CHANGE_MODIFICATION]
CONF_LAST_READING: Final = "last_reading"
CONF_NEXT_READING: Final = "next_reading"

TARIFF_BASE: Final = "base"
TARIFF_HPHC: Final = "hp_hc"
TARIFF_TYPES: Final = [TARIFF_BASE, TARIFF_HPHC]

# Subentries: one per extra measurement source.
SUBENTRY_SOURCE: Final = "source"
CONF_SOURCE_ENTITY: Final = "entity_id"
CONF_SOURCE_NAME: Final = "name"

SOURCE_HOST: Final = "host"

BUCKET_HP: Final = "hp"
BUCKET_HC: Final = "hc"

# Two years of daily values, plus a margin, for the comparisons of the next versions.
RETENTION_DAYS: Final = 800
# A gap longer than this (HA stopped for months) is cut: older energy is not spread.
MAX_GAP_DAYS: Final = 400
# A decrease of less than this share is a measurement dip, not a meter reset.
RESET_TOLERANCE: Final = 0.1
# Below this elapsed time, today alone is too short to estimate a daily cost.
MIN_ESTIMATE_SECONDS: Final = 3600

ISSUE_READING_DUE: Final = "reading_date_passed"
ISSUE_SOURCE_MISSING: Final = "source_missing"

SIGNAL_UPDATE: Final = f"{DOMAIN}_update_{{}}"
