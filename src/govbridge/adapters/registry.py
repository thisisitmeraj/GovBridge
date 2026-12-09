"""Central provider discovery and operation dispatch."""

from .base import BaseAdapter
from .contracts import OperationRequest, OperationResult, Provider
from .providers import (
    DigiLockerAdapter,
    IRCTCAdapter,
    KSRTCAdapter,
    TNEPassAdapter,
    TNSTCSETCAdapter,
)

_ADAPTERS: dict[Provider, type[BaseAdapter]] = {
    "ksrtc": KSRTCAdapter,
    "tnstc_setc": TNSTCSETCAdapter,
    "irctc": IRCTCAdapter,
    "digilocker": DigiLockerAdapter,
    "tn_epass": TNEPassAdapter,
}


def get_adapter(provider: Provider) -> BaseAdapter:
    adapter = _ADAPTERS.get(provider)

    if adapter is None:
        raise ValueError("Unsupported provider")

    return adapter()


def execute_operation(request: OperationRequest) -> OperationResult:
    return get_adapter(request.provider).execute(request)


def list_providers() -> tuple[Provider, ...]:
    return tuple(_ADAPTERS)
