"""Provider profiles. Only public metadata crosses the local HTTP boundary."""

from dataclasses import dataclass, field
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

type ProviderId = Literal["mock", "deepseek", "kimi", "compatible", "local"]
IDS = get_args(ProviderId.__value__)
NAMES = {
    "mock": "本机模板",
    "deepseek": "DeepSeek",
    "kimi": "Kimi",
    "compatible": "兼容接口",
    "local": "本地模型",
}
MAX_OUTPUT = 1200


class ProviderInfo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: ProviderId
    name: str
    model: str
    destination: str
    local: bool
    input_rate: float
    output_rate: float
    configured: bool
    problem: str


@dataclass(frozen=True)
class Provider:
    id: ProviderId
    model: str
    destination: str
    # Hundredths of a yuan per million tokens. Never use floating point for billing.
    input_fen: int = 0
    output_fen: int = 0
    key: str = field(default="", repr=False)
    problem: str = ""

    @property
    def enabled(self) -> bool:
        return self.id != "mock" and not self.problem

    @property
    def record_name(self) -> str:
        # Preserve the existing identifiers and distinguish same-named gateway models.
        return self.model if self.id in ("mock", "deepseek") else f"{self.id}:{self.model}"

    @property
    def local(self) -> bool:
        return self.id in ("mock", "local")

    def public(self) -> ProviderInfo:
        return ProviderInfo(
            id=self.id,
            name=NAMES[self.id],
            model=self.model,
            destination=self.destination,
            local=self.local,
            input_rate=self.input_fen / 100,
            output_rate=self.output_fen / 100,
            configured=not self.problem,
            problem=self.problem,
        )

    def cost(self, inputs: int, outputs: int) -> int:
        # Round up to a whole micro-yuan, including sub-yuan token rates.
        return (inputs * self.input_fen + outputs * self.output_fen + 99) // 100

    def estimate(self, messages: list[dict[str, str]], *, max_tokens: int = MAX_OUTPUT) -> int:
        size = sum(len(m["content"].encode("utf-8")) for m in messages)
        return self.cost(size + 256, max_tokens)


TEMPLATE = Provider("mock", "mock", "")
DEEPSEEK = Provider(
    "deepseek",
    "deepseek-flash",
    "https://api.deepseek.com",
    200,
    800,
    problem="本机未授权或未配置 DeepSeek 密钥。",
)
