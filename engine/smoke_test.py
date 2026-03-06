from __future__ import annotations

from .pyjhora_runtime import apply_pyjhora_compat_patches


def main() -> None:
    # Just ensure the library imports, and patches run.
    r = apply_pyjhora_compat_patches(ayanamsa_mode="LAHIRI")
    print("OK: patches", r)


if __name__ == "__main__":
    main()
