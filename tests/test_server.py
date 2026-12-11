import httpx


def test_request_without_token_is_refused(server):
    _, base = server
    assert httpx.get(f"{base}/").status_code == 403
    assert httpx.get(f"{base}/api/events").status_code == 403


def test_opening_url_sets_cookie_and_serves_the_app(opened):
    _, client = opened
    page = client.get("/")
    assert page.status_code == 200
    assert "<div id=\"root\">" in page.text


def test_opening_url_with_wrong_token_is_refused(server):
    _, base = server
    with httpx.Client(base_url=base) as client:
        assert client.get("/open?token=nope").status_code == 403
        assert client.get("/").status_code == 403


def test_foreign_origin_is_refused_even_with_token(opened):
    _, client = opened
    assert client.get("/", headers={"Origin": "https://evil.example"}).status_code == 403
    own = str(client.base_url).rstrip("/")
    assert client.get("/", headers={"Origin": own}).status_code == 200


def test_foreign_host_is_refused(opened):
    # A page on another site that resolves its own name to 127.0.0.1 (DNS rebinding).
    _, client = opened
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
