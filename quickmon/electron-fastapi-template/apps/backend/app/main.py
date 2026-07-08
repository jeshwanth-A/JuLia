import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def _split_csv(value: str | None) -> list[str]:
  if not value:
    return []
  return [item.strip() for item in value.split(",") if item.strip()]


def _cors_origins() -> list[str]:
  origins = _split_csv(os.getenv("APP_CORS_ORIGINS"))
  frontend_origin = os.getenv("APP_FRONTEND_ORIGIN")
  if frontend_origin:
    origins.append(frontend_origin)
  return sorted(set(origins))


app = FastAPI(
  title="QuickMon Template Backend",
  version="1.0.0",
  docs_url="/docs",
  redoc_url=None,
)

app.add_middleware(
  CORSMiddleware,
  allow_origins=_cors_origins(),
  allow_origin_regex=r"https?://(localhost|127\.0\.0\.1):\d+" if os.getenv("APP_CORS_ALLOW_LOCALHOST", "1") == "1" else None,
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
  return {"status": "healthy"}

