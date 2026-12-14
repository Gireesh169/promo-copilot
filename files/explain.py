"""Plain-language reasons (rules, plus optional LLM)."""
import streamlit as st


# ---------- 2. EXPLAIN ----------
def explain(r):
    taste = "more than" if r.affinity > 1 else "at or below"
    note = "" if r.history else " The discount effect is assumed, not from past promotions."
    return (f"{r.segment} customers buy this category {taste} the average group "
            f"({r.affinity:.1f}x). {r.store} has {r.stock} units, and 4-week demand "
            f"would use {r.cover:.0%} of them. Extra profit over 4 weeks: "
            f"₹{r.extra_profit:,}. Extra units: {r.extra_units}. Risk: {r.risk}.{note}")


# ---------- LLM (writes words only, never calculates) ----------
def llm_explain(facts):
    try:
        import os
        import requests
        prompt = ("Explain this retail offer to a marketing manager in 3 short, "
                  "simple sentences: why it helps and what to watch. "
                  "Use only these facts and numbers: " + facts)
        reply = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
            json={"model": "openrouter/free",
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=30)
        reply.raise_for_status()
        return reply.json()["choices"][0]["message"]["content"]
    except Exception as error:
        st.warning(f"AI not available: {error}")
        return None
