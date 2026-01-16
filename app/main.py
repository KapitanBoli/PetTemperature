from fastapi import FastAPI, Response, HTTPException, Request
from contextlib import asynccontextmanager
import os
import time
import httpx

from prometheus_client import Counter, Histogram, Gauge, generate_latest

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
CITY = os.getenv("CITY", "Moscow")

if not OPENWEATHER_API_KEY:
    raise RuntimeError("OPENWEATHER_API_KEY is not set")

REQUEST_COUNT = Counter("http_requests_total", "Total HTTP requests")
REQUEST_LATENCY = Histogram("http_request_latency_seconds", "Request latency")
EXTERNAL_API_ERRORS = Counter("external_api_errors_total", "Weather API errors")
CURRENT_TEMPERATURE = Gauge("current_temperature_celsius", "Current temperature")

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=5)
    yield
    await app.state.http_client.aclose()

app = FastAPI(
    title="Async Weather App",
    lifespan=lifespan,
)

@app.get("/")
async def get_weather(request: Request):
    start_time = time.time()
    REQUEST_COUNT.inc()

    try:
        response = await request.app.state.http_client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": CITY,
                "appid": OPENWEATHER_API_KEY,
                "units": "metric",
            },
        )
        response.raise_for_status()
        data = response.json()

        temp = data["main"]["temp"]
        feels_like = data["main"]["feels_like"]

        CURRENT_TEMPERATURE.set(temp)

        return {
            "city": CITY,
            "temperature": temp,
            "feels_like": feels_like,
        }

    except Exception:
        EXTERNAL_API_ERRORS.inc()
        raise HTTPException(status_code=502, detail="Weather API error")

    finally:
        REQUEST_LATENCY.observe(time.time() - start_time)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")
