from enum import Enum


class DriftHardwareSku(str, Enum):
    """Logger SKUs aligned with the hardware plan (Box v1 / Box Pro)."""

    BOX_V1 = "box_v1"
    BOX_PRO = "box_pro"
    TRACKSIDE_APPLIANCE = "trackside_appliance"
    PHONE_ONLY = "phone_only"


# Confirmed product priority for engineering and ingest defaults.
DEFAULT_SKU_ROADMAP: tuple[DriftHardwareSku, ...] = (
    DriftHardwareSku.BOX_V1,
    DriftHardwareSku.BOX_PRO,
    DriftHardwareSku.TRACKSIDE_APPLIANCE,
)


def hardware_sku_priority() -> tuple[DriftHardwareSku, ...]:
    """Ordered SKUs: lead Box v1 logger, then Box Pro; trackside appliance is optional third."""
    return DEFAULT_SKU_ROADMAP
