from __future__ import annotations

from app.brain.implementations import KeywordIntentRouter
from app.configuration import AppCatalog, AppEntry
from app.types import AppTargetKind, Transcript


def test_router_routes_open_app_and_url_and_status() -> None:
    catalog = AppCatalog(
        apps={
            "chrome": AppEntry(
                canonical_name="chrome",
                aliases=["google chrome", "chrome"],
                executable_candidates=["chrome.exe"],
            ),
            "instagram": AppEntry(
                canonical_name="instagram",
                aliases=["instagram"],
                url="https://www.instagram.com/",
            ),
        }
    )
    router = KeywordIntentRouter(catalog)

    open_app_intent = router.route(Transcript(text="open chrome"))
    open_url_intent = router.route(Transcript(text="open instagram"))
    status_intent = router.route(Transcript(text="what are you doing"))

    assert open_app_intent.name == "open_app"
    assert open_app_intent.route_tier.value == "native"
    assert open_app_intent.matches[0].kind == AppTargetKind.APP
    assert open_url_intent.name == "open_url"
    assert open_url_intent.matches[0].kind == AppTargetKind.URL
    assert status_intent.name == "report_status"
