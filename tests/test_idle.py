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
