import os

# Comma-separated list of frontend origins allowed by CORS. The first entry is the
# canonical frontend URL used for redirects (e.g. after the Strava OAuth callback).
FRONTEND_ORIGINS = [
    o.strip()
    for o in os.getenv("FRONTEND_URL", "http://localhost:5173,http://localhost:3000").split(",")
    if o.strip()
]
FRONTEND_URL = FRONTEND_ORIGINS[0]
