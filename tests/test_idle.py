from pod_convo.idle import Idle


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def minutes(self, minutes: float) -> None:
        self.now += minutes * 60


def watch(windows=0, busy=False):
    state = {"windows": windows, "busy": busy}
    clock = Clock()
    idle = Idle(windows=lambda: state["windows"], busy=lambda: state["busy"], clock=clock)
    return idle, state, clock


def test_quits_after_30_minutes_with_no_window_and_nothing_working():
    idle, _, clock = watch()
    assert not idle.should_quit()
    clock.minutes(29)
    assert not idle.should_quit()
    clock.minutes(1)
    assert idle.should_quit()


def test_an_open_window_keeps_it_running():
    idle, state, clock = watch(windows=1)
    clock.minutes(45)
    assert not idle.should_quit()
    state["windows"] = 0  # the window closed: the 30 minutes start now
    assert not idle.should_quit()
    clock.minutes(29)
    assert not idle.should_quit()
    clock.minutes(1)
    assert idle.should_quit()


def test_work_keeps_it_running_and_restarts_the_wait():
    idle, state, clock = watch(busy=True)
    clock.minutes(60)
    assert not idle.should_quit()
    state["busy"] = False
    assert not idle.should_quit()
    clock.minutes(20)
    state["busy"] = True
    assert not idle.should_quit()
    state["busy"] = False
    clock.minutes(20)
    assert not idle.should_quit()


def test_a_summary_waiting_for_a_usage_limit_counts_as_work_but_waiting_for_sign_in_does_not(opened, episode_folder):
    import json

    app, _ = opened
    folder = episode_folder / "All-In Podcast" / "2026-11-17 Databricks CEO [1bR0gtecoHU]"
    folder.mkdir(parents=True)

    def waiting(reason):
        episode = {"id": "1bR0gtecoHU", "title": "Databricks CEO", "show": "All-In Podcast", "duration": 3726,
                   "status": "waiting_ai", "step": "summary",
                   "waiting_for_ai": {"reason": reason, "details": "", "resets_at": None, "since": 0, "ai": "claude"}}
        (folder / "episode.json").write_text(json.dumps(episode))

    waiting("signed_out")
    assert app.state.busy() is False
    waiting("usage_limit")  # it carries on by itself at the reset time, even with the window closed
    assert app.state.busy() is True
