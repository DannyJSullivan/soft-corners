"""How long an answer of the API may be kept. One that sets nothing is private: config/middleware.py."""

# Only for answers that are the same for everyone.
PUBLIC = "public, max-age=0, s-maxage=3600"  # an hour at Vercel, and never in the browser
