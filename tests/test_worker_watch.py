"""A worker process that dies (native crash) is noticed: the job resumes once, then shows an error."""

import threading
import time

from sqlmodel import select

from adteam.api.server import start_worker, watch_worker
from adteam.api.worker import note_worker_crash
from adteam.config import get_settings
from adteam.storage import Campaign, Event, Job, session
from tests.test_api import _product


def _job(kind="run", status="running", camp_status="running") -> tuple[str, str]:
    db = get_settings().db_path
    with session(db) as s:
        c = Campaign(name="Crash test", status=camp_status, product=_product())
        s.add(c)
        s.commit()
        j = Job(campaign_id=c.id, kind=kind, status=status)
        s.add(j)
        s.commit()
        return c.id, j.id


def _state(cid: str, jid: str) -> tuple[str, str, str | None]:
    with session(get_settings().db_path) as s:
        j = s.get(Job, jid)
        return s.get(Campaign, cid).status, j.status, j.error_plain


def test_second_crash_of_a_job_shows_an_error():
    cid, jid = _job()
    crashes: dict[str, int] = {}
    note_worker_crash(crashes, 3221225477)
    assert _state(cid, jid) == ("running", "running", None)  # left for the next worker to resume
    note_worker_crash(crashes, 3221225477)
    camp, job, plain = _state(cid, jid)
    assert (camp, job) == ("error", "error") and "Press Retry" in plain
    with session(get_settings().db_path) as s:
        assert s.exec(select(Event).where(Event.job_id == jid, Event.status == "error")).first()
        assert "3221225477" in s.get(Job, jid).error_detail


def test_video_job_crash_leaves_the_finished_campaign_alone():
    cid, jid = _job(kind="video", camp_status="done")
    note_worker_crash({jid: 1}, 1)
    assert _state(cid, jid)[:2] == ("done", "error")


def test_giving_up_also_stops_waiting_jobs():
    cid, jid = _job(status="queued", camp_status="queued")
    note_worker_crash({}, 1, give_up=True)
    assert _state(cid, jid)[:2] == ("error", "error")


class _Dead:
    exitcode = 3221225477

    def is_alive(self):
        return False


class _Alive:
    exitcode = None

    def is_alive(self):
        return True


def test_watcher_restarts_a_dead_worker_and_stops_cleanly():
    cid, jid = _job()
    holder, started = [_Dead(), None], []
    stopping = threading.Event()

    def start():
        started.append(1)
        return [_Alive(), None]

    t = threading.Thread(target=watch_worker, args=(holder, stopping), kwargs={"start": start, "interval": 0.01})
    t.start()
    deadline = time.time() + 10
    while not started and time.time() < deadline:
        time.sleep(0.01)
    stopping.set()
    t.join(timeout=5)
    assert started == [1] and not t.is_alive() and isinstance(holder[0], _Alive)
    assert _state(cid, jid)[1] == "running"  # first crash: the new worker resumes it


def test_watcher_gives_up_instead_of_restarting_forever():
    cid, jid = _job(status="queued", camp_status="queued")
    started = []

    def start():
        started.append(1)
        return [_Dead(), None]

    t = threading.Thread(target=watch_worker, args=([_Dead(), None], threading.Event()),
                         kwargs={"start": start, "interval": 0.01})
    t.start()
    t.join(timeout=20)
    assert not t.is_alive() and len(started) == 5
    assert _state(cid, jid)[:2] == ("error", "error")


def test_real_worker_killed_mid_run_is_restarted_and_resumes(monkeypatch, tmp_path):
    """Spawn the real worker, kill it with a job running, and see a new worker finish the job."""
    monkeypatch.setenv("ADTEAM_FAKE_DELAY", "0.3")
    db = get_settings().db_path
    with session(db) as s:
        c = Campaign(name="Killed", status="queued", product=_product(), preset="speed", backend="fake", mode="guided",
                     folder=str(tmp_path / "killed"))
        s.add(c)
        s.commit()
        j = Job(campaign_id=c.id, kind="run", status="queued", thread_id=c.id)
        s.add(j)
        s.commit()
        cid, jid = c.id, j.id
    holder = list(start_worker())
    stopping = threading.Event()
    t = threading.Thread(target=watch_worker, args=(holder, stopping), kwargs={"interval": 0.2}, daemon=True)
    t.start()
    first = holder[0]
    try:
        deadline = time.time() + 90
        while _state(cid, jid)[1] != "running" and time.time() < deadline:
            time.sleep(0.1)
        assert _state(cid, jid)[1] == "running"
        first.kill()
        while holder[0] is first and time.time() < deadline:
            time.sleep(0.1)
        assert holder[0] is not first  # restarted
        while _state(cid, jid)[1] not in ("needs_you", "error") and time.time() < deadline:
            time.sleep(0.2)
        assert _state(cid, jid)[1] == "needs_you"  # the first checkpoint: the resumed run got there
    finally:
        stopping.set()
        t.join(timeout=5)
        holder[1].set()
        holder[0].join(timeout=10)
        if holder[0].is_alive():
            holder[0].kill()
