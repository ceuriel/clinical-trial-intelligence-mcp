from __future__ import annotations

import os
from pathlib import Path

import modal


APP_NAME = "clinical-trial-intelligence-mcp"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("build-essential", "gcc")
    .pip_install_from_requirements("requirements.txt")
    .env(
        {
            "LOG_LEVEL": "INFO",
            "BIOMCP_MODE": "off",
            "ENABLE_COUNTERFACTUALS": "true",
        }
    )
    .add_local_python_source("clinical_trial_intelligence_mcp")
)

app = modal.App(APP_NAME, image=image)

function_kwargs: dict[str, object] = {
    "timeout": 300,
}

if Path(".env").exists():
    function_kwargs["secrets"] = [modal.Secret.from_dotenv(".env")]
else:
    secret_values = {
        key: value
        for key in (
            "PUBMED_EMAIL",
            "BIOMCP_MODE",
            "BIOMCP_HTTP_URL",
            "ENABLE_COUNTERFACTUALS",
            "LOG_LEVEL",
            "ALLOWED_HOSTS",
            "ALLOWED_ORIGINS",
            "USER_AGENT",
            "CACHE_TTL_SECONDS",
            "HTTP_TIMEOUT_SECONDS",
            "DEFAULT_TRIAL_LIMIT",
            "MAX_TRIAL_LIMIT",
        )
        if (value := os.environ.get(key))
    }
    if secret_values:
        function_kwargs["secrets"] = [modal.Secret.from_dict(secret_values)]


@app.function(**function_kwargs)
@modal.asgi_app()
def web():
    from clinical_trial_intelligence_mcp.server import create_app

    return create_app()
