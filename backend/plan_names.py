"""v2.2.0 release 3: the one set of poster plan names, used wherever a plan is
named to a person (logs that people read, the list view, the plan box, help).
frontend/src/services/posterModes.ts MODE_LABELS holds the same names."""

MODE_NAMES = {
    "full": "Simposter design",
    "mediux": "MediUX, no overlays",
    "mediux_overlay": "MediUX + overlays",
    "overlay_only": "Server's poster + overlays",
    "leave_alone": "Don't touch",
}
