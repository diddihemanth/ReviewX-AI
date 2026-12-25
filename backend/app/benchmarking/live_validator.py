"""Live LLM provider pre-flight validation (never leaks keys, never auto-falls back to mock)."""

from typing import Any, Dict

from app.core.config import Settings, detected_env_files
from app.services.llm_service import build_provider_for_agent, classify_provider_error


def validate_live_provider(
    settings: Settings,
    provider_name: str | None = None,
    model_name: str | None = None,
    probe_connectivity: bool = False,
) -> Dict[str, Any]:
    """Validate credentials and optionally probe live provider connectivity.

    Returns safe non-secret metadata suitable for UI pre-flight checks.
    """
    target_provider = (provider_name or settings.llm_provider or "gemini").strip().lower()
    target_model = (model_name or settings.llm_model).strip()
    env_files = detected_env_files()

    try:
        provider = build_provider_for_agent(
            settings,
            provider_name=target_provider,
            model_name=target_model,
            timeout_seconds=10,
        )
    except ValueError as exc:
        return {
            "provider": target_provider,
            "model": target_model,
            "credentials_present": False,
            "configured": False,
            "connectivity_checked": False,
            "reachable": False,
            "ready_for_live": False,
            "static_only_mode": True,
            "env_files_detected": env_files,
            "last_error_category": "unsupported_provider",
            "status": "unsupported_provider",
            "message": str(exc),
        }

    creds_ok = provider.is_configured
    if not creds_ok:
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "credentials_present": False,
            "configured": False,
            "connectivity_checked": False,
            "reachable": False,
            "ready_for_live": False,
            "static_only_mode": True,
            "env_files_detected": env_files,
            "last_error_category": "missing_credentials",
            "status": "missing_credentials",
            "message": (
                f"Credentials for provider '{provider.provider_name}' are not configured in .env or backend/.env. "
                "Running in static-only mode; live experiments will NOT silently fall back to mock."
            ),
        }

    if not probe_connectivity:
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "credentials_present": True,
            "configured": True,
            "connectivity_checked": False,
            "reachable": None,
            "ready_for_live": True,
            "static_only_mode": False,
            "env_files_detected": env_files,
            "last_error_category": None,
            "status": "credentials_configured",
            "message": f"Credentials detected for '{provider.provider_name}'. Click 'Test Connection' to verify live reachability.",
        }

    secret_hint = settings.gemini_api_key.strip() if provider.provider_name == "gemini" else ""
    try:
        res = provider.generate_json_with_metadata(
            'Return strictly {"status":"ok","findings":[]}.',
            system_instruction="You are a connectivity check endpoint. Return JSON only.",
        )
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "credentials_present": True,
            "configured": True,
            "connectivity_checked": True,
            "reachable": True,
            "ready_for_live": True,
            "static_only_mode": False,
            "env_files_detected": env_files,
            "last_error_category": None,
            "status": "ready",
            "usage_reported": res.usage_is_actual,
            "message": f"Live connectivity verified for {provider.provider_name}/{provider.model_name}.",
        }
    except Exception as exc:
        err_cat, err_msg, _retryable = classify_provider_error(exc, secret_hint=secret_hint)
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "credentials_present": True,
            "configured": True,
            "connectivity_checked": True,
            "reachable": False,
            "ready_for_live": False,
            "static_only_mode": True,
            "env_files_detected": env_files,
            "last_error_category": err_cat,
            "status": err_cat,
            "message": err_msg,
        }
