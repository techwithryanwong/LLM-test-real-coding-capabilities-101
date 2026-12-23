"""chartlab: saved library charts that users can redraw with their own companies, period and frequency.

See docs/architecture.md. Layers, in the order a redraw uses them:
    controls.py  what a user may change on a chart, and validation of their picks
    patch.py     rewrites the chart's saved plan and code for the new picks
    redraw.py    loads data for the patched plan and runs the transform and chart code
    checks.py    safety checks on the finished chart before it is returned
    client.py    the market-data vendor client
    runtime.py   helpers the saved chart code may call
    api.py       the HTTP API the web app calls
"""
