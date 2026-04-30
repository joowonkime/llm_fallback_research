"""LLM Fallback Runtime - minimal demo

When the original function fails due to selector drift, an LLM (mocked here)
observes the page and proposes an alternative plan to complete the same task.

Core pattern:
1. Original function stays untouched
2. @llm_fallback decorator catches the failure
3. Safety rules from the contract (in-memory representation of the yaml) are applied
4. Mock LLM proposes an alternative plan after observing the page
5. Retry with the new plan -> success
"""

# Mock site state
SITE = {
    "selectors": {
        "#order-id": "1234",
        "#customer-name": "Joowon",
        "#total": "$50",
    }
}


# Original function - fails on selector drift
def get_field(selector: str) -> str:
    if selector not in SITE["selectors"]:
        raise ValueError(f"Selector not found: {selector}")
    return SITE["selectors"][selector]


# Mock LLM provider - real implementation would call Anthropic / OpenAI / Gemini
def mock_llm_propose(failed_selector: str, page_observation: dict) -> str | None:
    """LLM proposes an alternative selector based on page observation
    (naive heuristic for demo purposes)."""
    print(f"  [LLM] observing page... available: {list(page_observation['selectors'].keys())}")
    target_prefix = failed_selector.split("-")[0]
    for sel in page_observation["selectors"]:
        if sel.startswith(target_prefix):
            print(f"  [LLM] proposing alternative: {sel}")
            return sel
    return None


# @llm_fallback decorator
def llm_fallback(contract: dict):
    """contract = in-memory representation of the setup-time yaml

    Example:
        {
            "mutation": False,           # does the function have side effects
            "result_schema": "string",   # expected result shape
            "max_retries": 1,            # number of fallback attempts
        }
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                print(f"[fallback] original failed: {e}")

                # safety gate - irreversible mutations are blocked without dry_run
                if contract.get("mutation") and not contract.get("dry_run"):
                    raise RuntimeError(
                        "mutation function - fallback blocked without dry_run"
                    )

                # observe + ask LLM (real impl: driver.observe() -> screenshot/DOM)
                page_observation = SITE
                alt = mock_llm_propose(args[0], page_observation)
                if alt is None:
                    raise RuntimeError("LLM could not propose alternative")

                # retry with new plan
                return func(alt, *args[1:], **kwargs)

        return wrapper

    return decorator


# Apply
@llm_fallback(contract={"mutation": False, "result_schema": "string", "max_retries": 1})
def get_field_safe(selector: str) -> str:
    return get_field(selector)


if __name__ == "__main__":
    print("=== Case 1: original selector works ===")
    print(get_field_safe("#order-id"))
    print()

    print("=== Case 2: selector drift - fallback engages ===")
    # site changed - #order-id renamed to #order-no
    SITE["selectors"] = {
        "#order-no": "1234",
        "#customer-name": "Joowon",
        "#total": "$50",
    }
    print(get_field_safe("#order-id"))
    print()

    print("=== Case 3: mutation function - safety gate blocks ===")

    @llm_fallback(contract={"mutation": True, "dry_run": False})
    def submit_order(selector: str) -> str:
        return get_field(selector)  # hypothetical mutation

    try:
        submit_order("#submit-button")
    except RuntimeError as e:
        print(f"  blocked: {e}")
