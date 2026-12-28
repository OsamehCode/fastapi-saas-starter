"""fastapi-saas-starter: a small, original FastAPI SaaS backend starter.

Importing this package does not import FastAPI. The core modules
(:mod:`fastapi_saas_starter.config`, :mod:`fastapi_saas_starter.security`,
:mod:`fastapi_saas_starter.db`, :mod:`fastapi_saas_starter.services`) use
only the Python standard library; only :mod:`fastapi_saas_starter.api`
(and ``main``) require FastAPI.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
