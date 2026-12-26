from abc import ABC, abstractmethod


class AIProviderError(RuntimeError):
    pass


class AIProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, tenant_id: str) -> str:
        raise NotImplementedError


class GroqCloudAdapter(AIProvider):
    def __init__(self, api_key: str = "") -> None:
        self.api_key = api_key

    async def generate(self, prompt: str, tenant_id: str) -> str:
        if not self.api_key:
            raise AIProviderError("GroqCloud is not configured")
        raise AIProviderError("Live AI calls require authorised provider setup")


class DeterministicTestProvider(AIProvider):
    async def generate(self, prompt: str, tenant_id: str) -> str:
        return "Test provider response: no operational action was taken."
