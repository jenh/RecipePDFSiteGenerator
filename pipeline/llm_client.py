#!/usr/bin/env python3
"""
Unified LLM client supporting:
  - Google Gemini (default): google-genai >= 3.5.0 Interactions API
  - OpenAI-compatible gateways: OpenRouter, OpenAI, Ollama, LM Studio, LiteLLM, etc.
"""

import base64
import json
import mimetypes
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_GEMINI_MODEL = 'gemini-4-hydrogen'
DEFAULT_GEMINI_THINKING_LEVEL = 'low'
DEFAULT_TIMEOUT_SECONDS = 90

# Standard Paid Tier rates in USD per 1M tokens (exact from Gemini API pricing docs, Dec 2026).
# Both models also have a Free Tier on Google AI Studio; OpenRouter prices may vary slightly.
MODEL_PRICING_PER_1M = {
    'gemini-4-hydrogen': (1.50, 7.50),
    'gemini-3.5-flash-lite': (0.30, 2.50),
    'openrouter/free': (0.0, 0.0),
}

# Conservative heuristic for a single recipe photo in multimodal vision calls
DEFAULT_IMAGE_INPUT_TOKENS = 1100


def estimate_text_tokens(text):
    """Approximate token count (~4 characters per token) for cost estimates."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def lookup_model_pricing(model, input_price=None, output_price=None):
    """Return (input_per_1m, output_per_1m, source_label) or (None, None, reason)."""
    if input_price is not None and output_price is not None:
        return float(input_price), float(output_price), 'custom override'

    if not model:
        return None, None, 'no model specified'

    key = model.strip().lower()
    if key in MODEL_PRICING_PER_1M:
        inp, out = MODEL_PRICING_PER_1M[key]
        return inp, out, 'published rate'

    # Match OpenRouter-style names like "google/gemini-3.5-flash-lite"
    if '/' in key:
        bare = key.split('/', 1)[1]
        if bare in MODEL_PRICING_PER_1M:
            inp, out = MODEL_PRICING_PER_1M[bare]
            return inp, out, f'published Google rate for {bare} (gateway rates may vary)'

    if key.endswith(':free'):
        return 0.0, 0.0, 'free model tier'

    return None, None, 'unknown model pricing (pass --input-price and --output-price)'


def print_cost_estimate(
    task_label,
    model,
    file_estimates,
    input_price=None,
    output_price=None,
    extra_note=None,
):
    """Print a zero-API-call cost estimate summary for a list of (name, in_tok, out_tok)."""
    total_in = sum(in_t for _, in_t, _ in file_estimates)
    total_out = sum(out_t for _, _, out_t in file_estimates)
    inp_rate, out_rate, rate_note = lookup_model_pricing(model, input_price, output_price)

    print(f"\nCost Estimate — {task_label}")
    print("=" * 60)
    print(f"Model:           {model or '(default: ' + DEFAULT_GEMINI_MODEL + ')'}")
    print(f"Pending files:   {len(file_estimates)}")
    print(f"Est. tokens:     {total_in:,} input  +  {total_out:,} output  =  {total_in + total_out:,} total")

    if inp_rate is not None and out_rate is not None:
        in_cost = (total_in / 1_000_000) * inp_rate
        out_cost = (total_out / 1_000_000) * out_rate
        total_cost = in_cost + out_cost
        print(f"Rates (/1M tok): ${inp_rate:.2f} input  /  ${out_rate:.2f} output  ({rate_note})")
        print(f"Est. cost:       ${total_cost:.5f}  (in: ${in_cost:.5f}, out: ${out_cost:.5f})")
    else:
        print(f"Est. cost:       unavailable — {rate_note}")

    if file_estimates and len(file_estimates) <= 15:
        print("\nPer-file breakdown:")
        for name, in_t, out_t in file_estimates:
            if inp_rate is not None and out_rate is not None:
                c = (in_t / 1_000_000) * inp_rate + (out_t / 1_000_000) * out_rate
                print(f"  - {name}: ~{in_t:,} in / ~{out_t:,} out  (~${c:.5f})")
            else:
                print(f"  - {name}: ~{in_t:,} in / ~{out_t:,} out")

    print("\nNotes:")
    print("  - Estimate only (no API calls made); actual output/thinking tokens may differ.")
    if extra_note:
        print(f"  - {extra_note}")
    print()


def detect_mime_type(image_path):
    """Return an image MIME type suitable for multimodal API requests."""
    mime_type, _ = mimetypes.guess_type(str(image_path))
    if mime_type and mime_type.startswith('image/'):
        return mime_type
    suffix = Path(image_path).suffix.lower()
    if suffix in ('.jpg', '.jpeg'):
        return 'image/jpeg'
    if suffix == '.png':
        return 'image/png'
    if suffix == '.webp':
        return 'image/webp'
    return 'image/jpeg'


def encode_image_b64(image_path):
    """Read an image file and return (base64_str, mime_type)."""
    image_path = Path(image_path)
    data = base64.b64encode(image_path.read_bytes()).decode('utf-8')
    return data, detect_mime_type(image_path)


def resolve_provider(provider=None):
    """Resolve provider name ('gemini' or 'openai') from arg or LLM_PROVIDER env var."""
    raw = (provider or os.getenv('LLM_PROVIDER') or 'gemini').strip().lower()
    if raw in ('gemini', 'google', 'google-genai'):
        return 'gemini'
    if raw in ('openai', 'openai-compat', 'openai_compat', 'openrouter', 'compat'):
        return 'openai'
    raise ValueError(
        f"Unsupported provider '{raw}'. Choose 'gemini' or 'openai' (OpenAI-compatible gateway)."
    )


class LLMClient:
    """Thin wrapper for vision OCR and structured JSON extraction across providers."""

    def __init__(
        self,
        provider=None,
        model=None,
        base_url=None,
        api_key=None,
        thinking_level=None,
        timeout=None,
        verbose=False,
    ):
        self.requested_provider = (provider or os.getenv('LLM_PROVIDER') or 'gemini').strip().lower()
        self.provider = resolve_provider(provider)
        self.base_url = base_url or os.getenv('OPENAI_BASE_URL') or None
        raw_timeout = timeout if timeout is not None else os.getenv('LLM_TIMEOUT', DEFAULT_TIMEOUT_SECONDS)
        self.timeout = int(raw_timeout)
        self.verbose = bool(verbose)

        if self.requested_provider == 'openrouter' and not self.base_url:
            self.base_url = 'https://openrouter.ai/api/v1'

        if self.provider == 'gemini':
            self.model = model or os.getenv('GEMINI_MODEL') or DEFAULT_GEMINI_MODEL
            configured_thinking = thinking_level or os.getenv('GEMINI_THINKING_LEVEL')
            if configured_thinking:
                self.thinking_level = configured_thinking.strip().lower()
            elif self.model.startswith('gemini-4-'):
                # gemini-4-* defaults to 'high', which is unnecessarily slow for OCR/JSON extraction
                self.thinking_level = DEFAULT_GEMINI_THINKING_LEVEL
            else:
                self.thinking_level = None
            self.api_key = self._resolve_gemini_key(api_key)
            self._client = self._init_gemini_client()
        else:
            self.model = model or os.getenv('OPENAI_MODEL') or ''
            self.thinking_level = None
            if not self.model:
                raise ValueError(
                    "OPENAI_MODEL must be set (or pass --model) when using an OpenAI-compatible provider "
                    "(for example: 'google/gemini-4-hydrogen' or 'openai/gpt-4o-mini' on OpenRouter)."
                )
            self.api_key = self._resolve_openai_key(api_key)
            self._client = self._init_openai_client()

    @staticmethod
    def _resolve_gemini_key(explicit_key=None):
        key = explicit_key or os.getenv('GEMINI_API_KEY')
        if key:
            return key
        legacy = os.getenv('GOOGLE_API_KEY')
        if legacy:
            print("Note: Using legacy GOOGLE_API_KEY. Consider renaming it to GEMINI_API_KEY in .env.")
            return legacy
        raise RuntimeError(
            "Missing GEMINI_API_KEY. Add GEMINI_API_KEY=... to .env or pass --provider openai."
        )

    def _resolve_openai_key(self, explicit_key=None):
        if explicit_key:
            return explicit_key
        is_openrouter = bool(self.base_url and 'openrouter.ai' in self.base_url.lower())
        if is_openrouter:
            key = os.getenv('OPENROUTER_API_KEY') or os.getenv('OPENAI_API_KEY')
        else:
            key = os.getenv('OPENAI_API_KEY') or os.getenv('OPENROUTER_API_KEY')
        if not key:
            # Local gateways (Ollama / LM Studio) often accept any placeholder key
            if self.base_url and any(h in self.base_url.lower() for h in ('localhost', '127.0.0.1')):
                return 'local-placeholder'
            raise RuntimeError(
                "Missing OPENAI_API_KEY (or OPENROUTER_API_KEY). Add it to .env before running."
            )
        return key

    def _init_gemini_client(self):
        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError(
                "google-genai SDK is not installed. Run: python -m pip install -U 'google-genai>=3.5.0'"
            ) from exc
        return genai.Client(
            api_key=self.api_key,
            http_options={'timeout': self.timeout * 1000},
        )

    def _init_openai_client(self):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "openai SDK is not installed. Run: python -m pip install -U 'openai>=1.0.0'"
            ) from exc

        default_headers = {}
        if self.base_url and 'openrouter.ai' in self.base_url.lower():
            site_url = os.getenv('OPENROUTER_SITE_URL')
            app_name = os.getenv('OPENROUTER_APP_NAME', 'GrannysRecipes')
            if site_url:
                default_headers['HTTP-Referer'] = site_url
            if app_name:
                default_headers['X-Title'] = app_name

        kwargs = {'api_key': self.api_key, 'timeout': self.timeout, 'max_retries': 0}
        if self.base_url:
            kwargs['base_url'] = self.base_url
        if default_headers:
            kwargs['default_headers'] = default_headers
        return OpenAI(**kwargs)

    def describe(self):
        """Short human-readable summary for console logs."""
        if self.provider == 'gemini':
            thinking_note = f", thinking={self.thinking_level}" if self.thinking_level else ''
            return f"gemini ({self.model}{thinking_note}, timeout={self.timeout}s)"
        endpoint = self.base_url or 'https://api.openai.com/v1'
        return f"openai-compat ({self.model} via {endpoint}, timeout={self.timeout}s)"

    def _log(self, msg):
        if self.verbose:
            print(f"  [verbose] {msg}", flush=True)

    def _gemini_generation_config(self):
        if self.thinking_level:
            return {'thinking_level': self.thinking_level}
        return None

    @staticmethod
    def _is_format_error(exc):
        """Only fall back across response_format modes for schema/format rejections."""
        msg = str(exc).lower()
        return any(k in msg for k in ('response_format', 'json_schema', 'structured', 'schema', 'unsupported'))

    def transcribe_image(self, image_path, prompt):
        """Send an image + prompt and return the transcribed plain text."""
        image_b64, mime_type = encode_image_b64(image_path)
        start = time.monotonic()
        self._log(
            f"Sending OCR request: provider={self.provider}, model={self.model}, "
            f"mime={mime_type}, b64_len={len(image_b64)}, timeout={self.timeout}s"
        )
        print(f"  → Sending OCR request to {self.model} (timeout={self.timeout}s)...", flush=True)

        if self.provider == 'gemini':
            kwargs = {
                'model': self.model,
                'input': [
                    {'type': 'text', 'text': prompt},
                    {'type': 'image', 'data': image_b64, 'mime_type': mime_type},
                ],
            }
            gen_cfg = self._gemini_generation_config()
            if gen_cfg:
                kwargs['generation_config'] = gen_cfg
            interaction = self._client.interactions.create(**kwargs)
            elapsed = time.monotonic() - start
            usage = getattr(interaction, 'usage', None)
            tok = f", tokens={usage.total_tokens}" if usage and getattr(usage, 'total_tokens', None) else ''
            print(f"  ↳ OCR done in {elapsed:.1f}s{tok}", flush=True)
            text = interaction.output_text
            if text:
                self._log(f"OCR response ({len(text)} chars): {text[:300]!r}")
            return text.strip() if text else None

        is_openrouter = bool(self.base_url and 'openrouter.ai' in self.base_url.lower())
        kwargs = {
            'model': self.model,
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': prompt},
                        {
                            'type': 'image_url',
                            'image_url': {'url': f'data:{mime_type};base64,{image_b64}'},
                        },
                    ],
                }
            ],
        }
        if is_openrouter and 'gemini-4' in self.model.lower():
            kwargs['extra_body'] = {'reasoning': {'effort': self.thinking_level or 'low'}}
        response = self._client.chat.completions.create(**kwargs)
        elapsed = time.monotonic() - start
        actual_model = getattr(response, 'model', None)
        model_info = f" [model: {actual_model}]" if actual_model and actual_model != self.model else ''
        usage = getattr(response, 'usage', None)
        if usage:
            self._log(f"usage={usage}")
        print(f"  ↳ OCR done in {elapsed:.1f}s{model_info}", flush=True)
        content = response.choices[0].message.content if response.choices else None
        if content:
            self._log(f"OCR response ({len(content)} chars): {content[:300]!r}")
        return content.strip() if content else None

    def generate_structured_json(self, prompt, json_schema, schema_name='structured_output'):
        """Generate JSON matching json_schema across Gemini or OpenAI-compatible gateways."""
        start = time.monotonic()

        if self.provider == 'gemini':
            self._log(
                f"Sending structured request: model={self.model}, thinking={self.thinking_level}, "
                f"prompt_len={len(prompt)}, timeout={self.timeout}s"
            )
            print(f"  → Sending structured request to {self.model} (timeout={self.timeout}s)...", flush=True)
            kwargs = {
                'model': self.model,
                'input': prompt,
                'response_format': {
                    'type': 'text',
                    'mime_type': 'application/json',
                    'schema': json_schema,
                },
            }
            gen_cfg = self._gemini_generation_config()
            if gen_cfg:
                kwargs['generation_config'] = gen_cfg
            interaction = self._client.interactions.create(**kwargs)
            elapsed = time.monotonic() - start
            usage = getattr(interaction, 'usage', None)
            tok = f", tokens={usage.total_tokens}" if usage and getattr(usage, 'total_tokens', None) else ''
            print(f"  ↳ Parsed in {elapsed:.1f}s{tok}", flush=True)
            out = interaction.output_text or ''
            self._log(f"Raw output ({len(out)} chars): {out[:400]!r}")
            return out

        # OpenAI-compatible path:
        # On OpenRouter, json_object + schema instructions avoids a known runaway-loop /
        # thinking-leak issue seen with strict:false json_schema on Gemini models.
        is_openrouter = bool(self.base_url and 'openrouter.ai' in self.base_url.lower())
        schema_prompt = (
            f"{prompt}\n\n"
            f"Respond with ONLY valid JSON matching this schema (no commentary, no thinking inside fields):\n"
            f"{json.dumps(json_schema)}"
        )
        modes = (
            ({'type': 'json_object'}, None)
            if is_openrouter
            else (
                {
                    'type': 'json_schema',
                    'json_schema': {
                        'name': schema_name,
                        'schema': json_schema,
                        'strict': False,
                    },
                },
                {'type': 'json_object'},
                None,
            )
        )
        for response_format in modes:
            mode = response_format['type'] if response_format else 'plain'
            attempt_start = time.monotonic()
            endpoint = self.base_url or 'https://api.openai.com/v1'
            self._log(
                f"POST {endpoint}/chat/completions model={self.model} mode={mode} "
                f"prompt_len={len(schema_prompt)} timeout={self.timeout}s"
            )
            print(f"  → Calling {self.model} ({mode} mode, timeout={self.timeout}s)...", flush=True)
            try:
                kwargs = {
                    'model': self.model,
                    'messages': [{'role': 'user', 'content': schema_prompt}],
                    'temperature': 0.0,
                    'max_tokens': 4096,
                }
                if is_openrouter and 'gemini-4' in self.model.lower():
                    # Keep reasoning lightweight on OpenRouter so Gemini 4 doesn't overthink fragments
                    kwargs['extra_body'] = {'reasoning': {'effort': 'low'}}
                if response_format is not None:
                    kwargs['response_format'] = response_format
                response = self._client.chat.completions.create(**kwargs)
                elapsed = time.monotonic() - attempt_start
                actual_model = getattr(response, 'model', None)
                model_info = f" [model: {actual_model}]" if actual_model and actual_model != self.model else ''
                choice = response.choices[0] if response.choices else None
                finish_reason = getattr(choice, 'finish_reason', None)
                usage = getattr(response, 'usage', None)
                if usage or finish_reason:
                    self._log(f"finish_reason={finish_reason}, usage={usage}")
                if finish_reason == 'error':
                    raise RuntimeError(f"Gateway returned finish_reason=error for {self.model}")
                if finish_reason == 'length':
                    print(f"  ↳ Warning: output hit max_tokens ({mode} mode) — may be truncated or looping", flush=True)
                print(f"  ↳ Parsed ({mode}) in {elapsed:.1f}s{model_info}", flush=True)
                content = choice.message.content if choice else None
                if content:
                    self._log(f"Raw output ({len(content)} chars): {content[:400]!r}")
                    return content
                print(f"  ↳ Empty response in {mode} mode; trying fallback...", flush=True)
            except Exception as exc:
                elapsed = time.monotonic() - attempt_start
                self._log(f"Error after {elapsed:.1f}s: {type(exc).__name__}: {exc}")
                # If OpenRouter rejects extra_body reasoning param, retry cleanly without it once
                if is_openrouter and 'reasoning' in str(exc).lower() and 'extra_body' in kwargs:
                    print("  ↳ Gateway rejected reasoning param; retrying without it...", flush=True)
                    kwargs.pop('extra_body', None)
                    response = self._client.chat.completions.create(**kwargs)
                    choice = response.choices[0] if response.choices else None
                    content = choice.message.content if choice else None
                    if content:
                        return content
                if response_format is None or not self._is_format_error(exc):
                    raise
                print(f"  ↳ Gateway rejected {mode} format ({exc}); trying fallback...", flush=True)
                continue

        return ''
