"""Provider-specific adapters for approved GovBridge integrations."""

from .base import BaseAdapter


class KSRTCAdapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__("ksrtc")


class TNSTCSETCAdapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__("tnstc_setc")


class IRCTCAdapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__("irctc")


class DigiLockerAdapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__("digilocker")


class TNEPassAdapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__("tn_epass")
