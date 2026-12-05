from urllib.parse import urlsplit

LOGIN_PAGE = "https://web.blinkmap.com/login"
TOKEN_PATH = "/api/login/webapp/token"


def is_login_response(response):
    url = urlsplit(response.url)
    return (
        url.scheme == "https"
        and url.netloc == "pin.apiblink.ru"
        and url.path == TOKEN_PATH
        and response.request.method == "GET"
        and response.status == 200
    )


def receive_credentials():
    try:
        from playwright.sync_api import Error, TimeoutError as BrowserTimeout, sync_playwright
    except ImportError:
        raise ValueError("Install the project requirements and Playwright Chromium.") from None
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=False)
            try:
                page = browser.new_page()
                with page.expect_response(is_login_response, timeout=300_000) as pending:
                    page.goto(LOGIN_PAGE, wait_until="domcontentloaded")
                data = pending.value.json()
            finally:
                browser.close()
    except BrowserTimeout:
        raise ValueError("QR sign-in timed out. Start it again.") from None
    except Error:
        raise ValueError("QR sign-in closed or unavailable. Check Chromium and try again.") from None
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k].strip()
                                             for k in ("token", "refresh_token")):
        raise ValueError("Blink returned incomplete QR credentials.")
    return data["token"], data["refresh_token"]
