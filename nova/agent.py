from __future__ import annotations

import os
import time

os.environ.setdefault("BYPASS_TOOL_CONSENT", "true")

from strands import Agent
from strands.agent.conversation_manager import SlidingWindowConversationManager

from nova.config import AgentConfig, DEFAULT_CONFIG
from nova.hooks import ObservabilityPlugin
from nova.prompts import REPORT_PROMPT, SYSTEM_PROMPT
from nova.tools import ALL_TOOLS
from nova.ui import StreamHandler, Terminal


class NOVAAgent:
    """FinOps and cloud operations intelligence agent powered by Amazon Bedrock Nova Pro."""

    def __init__(self, config: AgentConfig = DEFAULT_CONFIG) -> None:
        self._config = config
        self._terminal = Terminal()
        self._obs = ObservabilityPlugin()
        self._stream = StreamHandler(show_tool_calls=True)
        self._start = time.monotonic()
        self._token_usage: dict = {}

        self._agent = Agent(
            model=config.build_model(),
            tools=ALL_TOOLS,
            system_prompt=SYSTEM_PROMPT,
            callback_handler=self._stream,
            conversation_manager=SlidingWindowConversationManager(
                window_size=config.window_size,
                should_truncate_results=True,
            ),
            hooks=[self._obs],
            agent_id=config.agent_id,
            name=config.agent_name,
            description=config.agent_description,
        )

    def run(self) -> None:
        self._terminal.welcome()

        while True:
            try:
                text = self._terminal.prompt().strip()
            except (EOFError, KeyboardInterrupt):
                self._exit()
                return

            if not text:
                continue

            if text in ("/quit", "/exit", "quit", "exit"):
                self._exit()
                return

            if text == "/help":
                self._terminal.commands()
                continue

            if text == "/reset":
                self._agent.messages.clear() if hasattr(self._agent, "messages") else None
                self._obs.tool_calls.clear()
                self._token_usage = {}
                self._terminal.info("Conversation cleared. Starting fresh.")
                continue

            if text == "/history":
                self._show_history()
                continue

            if text == "/report":
                self._generate_report()
                continue

            if text.startswith("/costs"):
                parts = text.split()
                days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
                text = f"Show me a full AWS cost summary for the past {days} days."

            self._terminal.rule()
            self._invoke(text)

    def _invoke(self, text: str) -> None:
        try:
            result = self._agent(text)
            if hasattr(result, "metrics") and result.metrics:
                self._token_usage = result.metrics.accumulated_usage or {}
            print()
        except Exception as e:
            err = str(e)
            if "AccessDenied" in err or "UnauthorizedClient" in err:
                self._terminal.error(
                    f"AWS permission error.\n\n{err}\n\n"
                    "Ensure your IAM credentials include the FinOps read policy."
                )
            elif "ResourceNotFoundException" in err and "model" in err.lower():
                self._terminal.error(
                    "Bedrock model not accessible.\n"
                    "Enable Nova Pro: AWS Console → Bedrock → Model Access (us-east-1)"
                )
            elif "connect" in err.lower() or "EndpointResolution" in err:
                self._terminal.error(
                    "Cannot reach AWS. Check your internet connection and run: aws configure"
                )
            else:
                self._terminal.error(f"Agent error: {err}")

    def _generate_report(self) -> None:
        self._terminal.rule("Generating FinOps Report")
        self._invoke(REPORT_PROMPT)

    def _show_history(self) -> None:
        messages = getattr(self._agent, "messages", [])
        recent = messages[-6:] if len(messages) >= 6 else messages
        if not recent:
            self._terminal.info("No conversation history yet.")
            return
        self._terminal.rule("Recent History")
        for msg in recent:
            role = msg.get("role", "?")
            content = msg.get("content", "")
            if isinstance(content, list):
                content = " ".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and "text" in block
                )
            if content:
                label = "you " if role == "user" else "nova"
                print(f"[{label}] {str(content)[:250]}")

    def _exit(self) -> None:
        elapsed = time.monotonic() - self._start
        self._terminal.metrics(self._token_usage, self._obs.summary(), elapsed)
