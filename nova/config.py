from __future__ import annotations

from dataclasses import dataclass

from botocore.config import Config
from strands.models.bedrock import BedrockModel


@dataclass
class AgentConfig:
    model_id: str = "us.amazon.nova-pro-v1:0"
    region_name: str = "us-east-1"
    temperature: float = 0.1      # Low: consistent cost analysis matters more than creative prose
    max_tokens: int = 4096
    window_size: int = 30         # 15 back-and-forth turns; FinOps investigations can run long
    agent_name: str = "NOVA"
    agent_description: str = "FinOps and cloud operations intelligence agent for AWS cost optimization"
    agent_id: str = "nova-finops-v1"

    def build_model(self) -> BedrockModel:
        return BedrockModel(
            model_id=self.model_id,
            region_name=self.region_name,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            boto_client_config=Config(
                retries={"max_attempts": 3, "mode": "adaptive"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )


DEFAULT_CONFIG = AgentConfig()
