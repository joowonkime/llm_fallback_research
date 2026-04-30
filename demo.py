"""LLM Fallback Runtime - minimal demo with step trace

When the original function fails due to selector drift, an LLM (mocked here)
observes the page and proposes an alternative plan to complete the same task.

Core pattern (observable in the trace below):
1. Original function stays untouched
2. @llm_fallback decorator catches the failure
3. Contract (yaml in real usage) gates the fallback - safety, schema, budget
4. LoopEngine: observe -> reason -> plan -> act -> verify
5. Result is schema-checked before returning
"""

# ============================================================
# Mock site state
# ============================================================
SITE = {
    "selectors": {
        "#order-id": "1234",
        "#customer-name": "Joowon",
        "#total": "$50",
    }
}


# ============================================================
# Original function - fails on selector drift
# ============================================================
def get_field(selector: str) -> str:
    if selector not in SITE["selectors"]:
        raise ValueError(f"selector not found: {selector}")
    return SITE["selectors"][selector]


# ============================================================
# Mock LLM provider - real impl would call Anthropic / OpenAI / Gemini
# ============================================================
def mock_llm_reason_and_plan(failed_selector: str, observation: dict) -> dict | None:
    """LLM reasons about the page observation and proposes a plan.
    Returns: { "alt_selector": str, "rationale": str } or None.
    """
    available = list(observation["selectors"].keys())
    print(f"      LLM input  : failed_selector={failed_selector!r}, observed={available}")
    target_prefix = failed_selector.split("-")[0]
    for sel in available:
        if sel.startswith(target_prefix):
            rationale = f"'{sel}' shares the prefix '{target_prefix}' with the failed selector"
            print(f"      LLM output : {{ alt_selector: {sel!r}, rationale: {rationale!r} }}")
            return {"alt_selector": sel, "rationale": rationale}
    print(f"      LLM output : no candidate found")
    return None


# ============================================================
# LoopEngine - observe -> reason -> plan -> act -> verify
# ============================================================
def loop_engine(func, args, kwargs, contract: dict):
    print("  [engine] observe   -> snapshot the page (DOM / screenshot)")
    observation = SITE  # real impl: driver.observe()

    print("  [engine] reason    -> ask LLM for an alternative plan")
    plan = mock_llm_reason_and_plan(args[0], observation)
    if plan is None:
        raise RuntimeError("LLM could not propose alternative")

    print(f"  [engine] act       -> retry func with {plan['alt_selector']!r}")
    result = func(plan["alt_selector"], *args[1:], **kwargs)

    print(f"  [engine] verify    -> result={result!r} ; schema={contract.get('result_schema')!r}")
    if contract.get("result_schema") == "string" and not isinstance(result, str):
        raise RuntimeError(f"result schema mismatch: expected string, got {type(result).__name__}")

    print(f"  [engine] success   -> returning to caller")
    return result


# ============================================================
# @llm_fallback decorator
# ============================================================
def llm_fallback(contract: dict):
    """contract = in-memory representation of the setup-time yaml

    Example:
        {
            "mutation": False,           # has side effects?
            "result_schema": "string",   # expected result shape
            "max_retries": 1,            # fallback attempts
            "dry_run": False,            # dry-run gate for mutations
        }
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                print(f"\n[fallback] caught   : {type(e).__name__}: {e}")
                print(f"[fallback] contract : {contract}")

                # safety gate - irreversible mutation blocked without dry_run
                if contract.get("mutation") and not contract.get("dry_run"):
                    raise RuntimeError(
                        "mutation function - fallback blocked without dry_run"
                    )

                # hand off to the loop engine
                return loop_engine(func, args, kwargs, contract)

        return wrapper

    return decorator


# ============================================================
# Apply
# ============================================================
@llm_fallback(contract={"mutation": False, "result_schema": "string", "max_retries": 1})
def get_field_safe(selector: str) -> str:
    return get_field(selector)


# ============================================================
# Demo
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("Case 1: original selector works (no fallback needed)")
    print("=" * 60)
    print(f"result: {get_field_safe('#order-id')!r}")

    print()
    print("=" * 60)
    print("Case 2: selector drift -> fallback engages")
    print("=" * 60)
    SITE["selectors"] = {  # site changed: #order-id renamed to #order-no
        "#order-no": "1234",
        "#customer-name": "Joowon",
        "#total": "$50",
    }
    print(f"result: {get_field_safe('#order-id')!r}")

    print()
    print("=" * 60)
    print("Case 3: mutation function -> safety gate blocks fallback")
    print("=" * 60)

    @llm_fallback(contract={"mutation": True, "dry_run": False})
    def submit_order(selector: str) -> str:
        return get_field(selector)  # hypothetical mutation

    try:
        submit_order("#submit-button")
    except RuntimeError as e:
        print(f"blocked: {e}")
