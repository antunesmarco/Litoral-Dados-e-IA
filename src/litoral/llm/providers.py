"""Provedores de LLM atrás do mesmo contrato (LLMClient). Trocar de provedor é configuração, não código.

- anthropic: API da Anthropic
- openai / azure_openai: OpenAI ou Azure OpenAI (deployment no lugar do modelo)
- bedrock: AWS Bedrock pela API Converse (qualquer modelo habilitado na conta)
- fake: linha de base determinística, sem rede, usada nos testes, no CI de PR e como baseline nas evals
"""
from __future__ import annotations

import os

from litoral.llm.base import LLMClient, LLMResponse, TransientLLMError
from litoral.llm.baseline import BaselineLLM


def _require_model(model: str, provider: str) -> str:
    if not model:
        raise ValueError(f"Defina LLM_MODEL para usar o provedor {provider}")
    return model


class AnthropicClient:
    provider = "anthropic"

    def __init__(self, model: str):
        import anthropic  # dependência opcional: pip install -e ".[anthropic]"

        self.model = _require_model(model, self.provider)
        self._client = anthropic.Anthropic()
        self._errors = (anthropic.RateLimitError, anthropic.APITimeoutError, anthropic.InternalServerError)

    def complete(self, system, messages, max_tokens=800, temperature=0.0) -> LLMResponse:
        try:
            r = self._client.messages.create(model=self.model, system=system, messages=messages,
                                             max_tokens=max_tokens, temperature=temperature)
        except self._errors as exc:
            raise TransientLLMError(str(exc)) from exc
        text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        return LLMResponse(text, self.model, r.usage.input_tokens, r.usage.output_tokens)


class OpenAIClient:
    provider = "openai"

    def __init__(self, model: str, azure: bool = False):
        import openai  # pip install -e ".[openai]"

        self.model = _require_model(model, "azure_openai" if azure else "openai")
        if azure:
            self.provider = "azure_openai"
            self._client = openai.AzureOpenAI(
                azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                api_key=os.environ["AZURE_OPENAI_API_KEY"],
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            )
        else:
            self._client = openai.OpenAI()
        self._errors = (openai.RateLimitError, openai.APITimeoutError, openai.InternalServerError)

    def complete(self, system, messages, max_tokens=800, temperature=0.0) -> LLMResponse:
        try:
            r = self._client.chat.completions.create(
                model=self.model, messages=[{"role": "system", "content": system}, *messages],
                max_tokens=max_tokens, temperature=temperature)
        except self._errors as exc:
            raise TransientLLMError(str(exc)) from exc
        return LLMResponse(r.choices[0].message.content or "", self.model,
                           r.usage.prompt_tokens, r.usage.completion_tokens)


class BedrockClient:
    provider = "bedrock"

    def __init__(self, model: str):
        import boto3  # pip install -e ".[bedrock]"

        self.model = _require_model(model, self.provider)
        self._client = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "us-east-1"))

    def complete(self, system, messages, max_tokens=800, temperature=0.0) -> LLMResponse:
        from botocore.exceptions import ClientError

        try:
            r = self._client.converse(
                modelId=self.model, system=[{"text": system}],
                messages=[{"role": m["role"], "content": [{"text": m["content"]}]} for m in messages],
                inferenceConfig={"maxTokens": max_tokens, "temperature": temperature})
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("ThrottlingException", "ServiceUnavailableException"):
                raise TransientLLMError(str(exc)) from exc
            raise
        return LLMResponse(r["output"]["message"]["content"][0]["text"], self.model,
                           r["usage"]["inputTokens"], r["usage"]["outputTokens"])


def get_client(provider: str, model: str = "") -> LLMClient:
    if provider == "fake":
        return BaselineLLM()
    if provider == "anthropic":
        return AnthropicClient(model)
    if provider == "openai":
        return OpenAIClient(model)
    if provider == "azure_openai":
        return OpenAIClient(model, azure=True)
    if provider == "bedrock":
        return BedrockClient(model)
    raise ValueError(f"Provedor desconhecido: {provider}")
