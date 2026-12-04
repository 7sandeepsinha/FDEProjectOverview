"""ABC vs Protocol, side by side.  Run from a Class 10 tree: python scratch/s4_abc_protocol.py"""

from meridian_workbench.ports import LlmClient, LlmReply, LlmRequest
from meridian_workbench.providers import AnthropicAdapter, ProviderAdapter

print("1. An ABC refuses an incomplete subclass, at the moment you build it")


class HalfAdapter(ProviderAdapter):
    name = "half"

    def _send(self, request, api_key):
        return None


try:
    HalfAdapter("k")
except TypeError as error:
    print("   TypeError:", error)

print("2. A Protocol asks for no inheritance at all")


class PlainFake:
    name = "plain"

    def complete(self, request: LlmRequest) -> LlmReply:
        return LlmReply("{}", request.model, 1, 1, "end_turn")


print("   LlmClient among PlainFake's parents:", LlmClient in PlainFake.__mro__)
print("   isinstance(PlainFake(), LlmClient):", isinstance(PlainFake(), LlmClient))
print(
    "   isinstance(AnthropicAdapter('k'), LlmClient):",
    isinstance(AnthropicAdapter("k"), LlmClient),
)
print(
    "   AnthropicAdapter is a ProviderAdapter:",
    isinstance(AnthropicAdapter("k"), ProviderAdapter),
)
print("   PlainFake is a ProviderAdapter:", isinstance(PlainFake(), ProviderAdapter))
