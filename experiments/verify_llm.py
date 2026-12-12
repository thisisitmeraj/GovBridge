from pydantic import BaseModel, ConfigDict

from govbridge.planning.gemini import GeminiClient


class JourneyOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: str
    destination: str
    travel: str


client = GeminiClient()

result = client.generate(
    "Extract journey details: Travel from Bengaluru to Ooty by bus.",
    JourneyOutput,
)

print(result.model_dump_json(indent=2))

assert result.origin == "Bengaluru"
assert result.destination == "Ooty"
assert result.travel == "bus"

print("LIVE STRUCTURED OUTPUT: PASSED")
