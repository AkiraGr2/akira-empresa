# Free-tier chat routing audit — 2026-11-30

Production previously retried duplicate Gemini routes and all keys, including a 404 alias. Gemini cooldown lookup used a different key from its writer. Groq chat omitted retrieved memories.

Changes: GPT-OSS 20B for fast conversations and voice, 120B first for long prompts; Gemini 3.8 Flash and explicit 3.5 Flash-Lite fallback; OpenRouter free router. Pro Preview and Enterprise Llama routes removed from this registry. Mistral chat disabled because its current Free mode excludes API inference. Existing credentials are retained.

Generation attempts share a 24-second monotonic budget, each network request at most 8 seconds; this is not an end-to-end latency guarantee (database, cold start and network overhead are separate). One credential per provider invocation, no SDK retries. Quota failures advance providers. Provider billing plans remain account-level configuration: model names alone cannot prove zero charges. No paid plan or billing changes are made.

Evidence: https://aistudio.google.com/docs/pricing ; https://console.groq.com/docs/rate-limits ; https://docs.mistral.ai/admin/billing-usage/usage-limits/ ; https://openrouter.ai/collections/free-models/

Validation: 22 local provider tests passed, including network-mocked actual function execution for quotas, cooldown, deadline, memory/context preservation, missing models and disabled Mistral. Production verification remains separate from these tests.
