"""Configuration of the optional evidence-navigation continuation protocol."""

VERSION = "gf-navigation-v2"


def navigation_mode(value: str | None) -> str:
    mode = (value if value is not None else "off").strip().lower()
    if mode not in {"off", "active"}:
        raise ValueError("GIGAFORGE_NAVIGATION must be off or active")
    return mode
