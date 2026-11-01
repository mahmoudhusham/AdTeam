"""Native Windows notifications (§9.1): a run finished, failed, or needs a decision.

Uses ``desktop-notifier`` (maintained; WinRT toasts on Windows). Never raises and never blocks
the worker: if notifications are off, unsupported, or fail, the GUI still shows everything.
"""

from __future__ import annotations

import asyncio
import logging
import threading

from adteam.config import Settings

log = logging.getLogger(__name__)
sent: list[tuple[str, str]] = []  # tests read this


def notify(settings: Settings, title: str, body: str) -> None:
    sent.append((title, body))
    if not settings.notifications:
        return

    def work() -> None:
        try:
            from desktop_notifier import DesktopNotifier

            asyncio.run(DesktopNotifier(app_name="AdTeam").send(title=title, message=body))
        except Exception as e:  # noqa: BLE001
            log.info("notification not shown: %s", e)

    threading.Thread(target=work, daemon=True, name="adteam-notify").start()
