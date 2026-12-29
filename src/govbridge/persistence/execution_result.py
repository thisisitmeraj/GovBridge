from govbridge.adapters.contracts import OperationResult
from govbridge.capabilities import capabilities

from .dispatch import DispatchResult


class InvalidProviderResult(RuntimeError):
    pass


def validate_provider_result(
    dispatch: DispatchResult,
    result: OperationResult,
) -> OperationResult:
    if not isinstance(result, OperationResult):
        raise InvalidProviderResult("Invalid provider response type")

    if result.request != dispatch.operation:
        raise InvalidProviderResult("Provider request mismatch")

    expected = capabilities(
        dispatch.operation.provider,
        dispatch.operation.operation,
    )

    if expected.mode != "ASSISTED":
        raise InvalidProviderResult("Provider capability is no longer supported")

    if result.capability != expected:
        raise InvalidProviderResult("Provider capability mismatch")

    if result.outcome != "AWAITING_USER":
        raise InvalidProviderResult("Unexpected provider outcome")

    if result.provenance != "LOCAL_CAPABILITY_REGISTRY":
        raise InvalidProviderResult("Unsupported result provenance")

    if result.observed_at.utcoffset() is None:
        raise InvalidProviderResult("Invalid observation timestamp")

    return result
