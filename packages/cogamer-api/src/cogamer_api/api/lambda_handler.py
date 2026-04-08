"""AWS Lambda handler — wraps the FastAPI app with Mangum."""

from mangum import Mangum

from cogamer_api.api.app import app

handler = Mangum(app, lifespan="off")
