import pandas as pd
from django.http import JsonResponse
from django.shortcuts import render

from . import data_engine
from . import pd_service


def index(request):
    return render(request, "charts/index.html", {"timeframes": list(data_engine.TIMEFRAMES.keys())})


def api_candles(request):
    tf = request.GET.get("tf", "1h")
    limit = min(int(request.GET.get("limit", 1500)), 5000)

    before = request.GET.get("before")
    after = request.GET.get("after")

    try:
        before_ts = pd.to_datetime(int(before), unit="s", utc=True) if before else None
        after_ts = pd.to_datetime(int(after), unit="s", utc=True) if after else None
        candles = data_engine.query_candles(tf, before=before_ts, after=after_ts, limit=limit)
    except FileNotFoundError as e:
        return JsonResponse({"error": str(e)}, status=404)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)

    return JsonResponse({"tf": tf, "candles": candles})


def api_pd_arrays(request):
    """Detected PD arrays (+ derived CE/MT lines) for the *same* window a
    matching /api/candles call would return — pass it identical tf/before/
    after/limit params so the overlay always matches what's on screen."""
    tf = request.GET.get("tf", "1h")
    limit = min(int(request.GET.get("limit", 1500)), 5000)

    before = request.GET.get("before")
    after = request.GET.get("after")

    try:
        before_ts = pd.to_datetime(int(before), unit="s", utc=True) if before else None
        after_ts = pd.to_datetime(int(after), unit="s", utc=True) if after else None
        window = data_engine.query_window_df(tf, before=before_ts, after=after_ts, limit=limit)
        result = pd_service.detect_window(window, tf)
    except FileNotFoundError as e:
        return JsonResponse({"error": str(e)}, status=404)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)

    return JsonResponse({"tf": tf, **result})


def api_bounds(request):
    try:
        earliest, latest = data_engine.data_bounds()
    except FileNotFoundError as e:
        return JsonResponse({"error": str(e)}, status=404)
    return JsonResponse({"earliest": earliest, "latest": latest})
