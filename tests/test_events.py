import json


def read_event(lines) -> tuple[str, dict]:
    """Read one SSE event (skipping keep-alive comments) from a line iterator."""
    kind, data = None, None
    for line in lines:
        if line.startswith("event: "):
            kind = line.removeprefix("event: ")
        elif line.startswith("data: "):
            data = json.loads(line.removeprefix("data: "))
        elif line == "" and kind:
            return kind, data
    raise AssertionError("stream ended")


def test_events_stream_says_hello_then_pushes_published_events(opened):
    app, client = opened
    with client.stream("GET", "/api/events") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.iter_lines()
        assert read_event(lines)[0] == "hello"

        app.state.events.publish("progress", {"episode": "abc", "pct": 40})

        assert read_event(lines) == ("progress", {"episode": "abc", "pct": 40})
