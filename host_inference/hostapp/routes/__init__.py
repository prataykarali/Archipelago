"""Route registry for the hosted Archipelago app.

One concern: registering every route group against a Flask app and its context.
Adding a feature means adding one module and one line here.
"""

from __future__ import annotations

from flask import Flask

from ..context import AppContext
from . import (
    analytics,
    auth,
    chat,
    graph,
    ingest,
    library,
    pages,
    reader,
    research_enrichment_retry,
    research_graph,
    research_intake,
    research_intelligence,
    research_intelligence_schedule,
    research_jobs,
    research_projection,
    research_schedule,
    scholarly,
    static,
)

MODULES = (
    pages,
    analytics,
    graph,
    auth,
    library,
    reader,
    static,
    chat,
    ingest,
    scholarly,
    research_graph,
    research_enrichment_retry,
    research_intake,
    research_intelligence,
    research_intelligence_schedule,
    research_jobs,
    research_projection,
    research_schedule,
)


def register_routes(app: Flask, ctx: AppContext) -> None:
    """Register all hosted route groups on ``app``."""
    for module in MODULES:
        module.register(app, ctx)
