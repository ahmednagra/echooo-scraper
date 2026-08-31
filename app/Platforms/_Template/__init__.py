# app/Platforms/_Template/__init__.py
"""Copy this folder to add a platform. See docs/ADDING_A_PLATFORM.md.

    PYTHONPATH=. python scripts/new_platform.py twitch --root https://www.twitch.tv

The leading underscore keeps it out of the registry and out of `find()`. It is a
template, not a platform, and it must never be capturable.
"""
