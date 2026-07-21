"""Optional third-party runtime patches isolated from business modules."""
from __future__ import annotations

import warnings


def patch_paddlex_dependency_guards() -> bool:
    try:
        import paddlex.utils.deps
    except ImportError:
        return False

    def bypass_decorator(*args, **kwargs):
        def decorator(func):
            return func

        return decorator

    paddlex.utils.deps.require_extra = bypass_decorator
    paddlex.utils.deps.require_deps = bypass_decorator
    return True


def configure_third_party_noise_filters() -> None:
    """Suppress one known optional-tool warning without hiding real errors."""
    warnings.filterwarnings(
        "ignore",
        message=r"No ccache found\..*",
        category=UserWarning,
        module=r"paddle\.utils\.cpp_extension\.extension_utils",
    )
