"""Streamlit chat-style GUI for the Debate Arena.

Run with:
    uv run streamlit run src/debate_arena/ui/streamlit_app.py
"""

from __future__ import annotations

import asyncio
from typing import Any

import streamlit as st

from debate_arena.sdk.events import SDKEvent
from debate_arena.sdk.sdk import DebateSDK

st.set_page_config(page_title="AI Debate Arena", page_icon=":speech_balloon:", layout="wide")


def _role_avatar(role: str) -> str:
    return {
        "pro": ":material/thumb_up:",
        "con": ":material/thumb_down:",
        "judge": ":material/gavel:",
        "father": ":material/forum:",
    }.get(role, ":material/person:")


def _render_argument(message: dict[str, Any]) -> None:
    role = message.get("from", "?")
    side_label = "PRO" if role == "pro" else "CON" if role == "con" else role.upper()
    with st.chat_message(role, avatar=_role_avatar(role)):
        st.markdown(f"**{side_label} — round {message.get('round', '?')}**")
        st.write(message.get("content", ""))
        cites = message.get("citations") or []
        if cites:
            with st.expander(f"Sources ({len(cites)})"):
                for i, c in enumerate(cites, 1):
                    st.markdown(
                        f"**[{i}]** [{c.get('title', c.get('url', ''))}]({c.get('url', '')})"
                    )
                    if c.get("snippet"):
                        st.caption(c["snippet"])
        meta = message.get("metadata") or {}
        if meta.get("cost_usd") is not None:
            st.caption(
                f"tokens in/out: {meta.get('tokens_in', 0)}/{meta.get('tokens_out', 0)} · "
                f"cost: ${meta.get('cost_usd', 0):.4f} · "
                f"{meta.get('provider', '?')}/{meta.get('model', '?')}"
            )


def _render_verdict(data: dict[str, Any]) -> None:
    verdict = data.get("verdict", {})
    totals = data.get("weighted_totals", {})
    winner = verdict.get("winner", "?").upper()
    st.divider()
    st.success(f"**Winner: {winner}**")
    cols = st.columns(2)
    for col, side in zip(cols, ("pro", "con"), strict=True):
        with col:
            st.subheader(side.upper())
            scores = verdict.get("scores", {}).get(side, {})
            for k, v in scores.items():
                st.progress(min(max(float(v), 0.0), 1.0), text=f"{k}: {v:.2f}")
            if side in totals:
                st.metric("Weighted total", f"{totals[side]:.3f}")
    st.markdown("**Rationale**")
    st.write(verdict.get("rationale", ""))


def _stream_debate_blocking(progress_placeholder: Any) -> dict[str, Any]:
    """Run the debate, rendering events as they arrive. Returns the final result snapshot."""
    sdk = DebateSDK()
    transcript: list[dict[str, Any]] = []
    verdict_block: dict[str, Any] | None = None

    async def runner() -> None:
        nonlocal verdict_block
        async for event in sdk.stream_debate():
            assert isinstance(event, SDKEvent)
            if event.kind == "argument":
                transcript.append(event.data)
                _render_argument(event.data)
            elif event.kind == "phase":
                progress_placeholder.info(f"Phase: {event.data.get('name', '?')}")
            elif event.kind == "verdict":
                verdict_block = event.data
                _render_verdict(event.data)

    asyncio.run(runner())
    return {"transcript": transcript, "verdict": verdict_block}


def main() -> None:
    sdk = DebateSDK()
    debate_cfg = sdk.debate_config()
    setup = sdk.setup()

    st.title(":speech_balloon: AI Debate Arena")
    st.caption(f"v{sdk.version} · multi-process Father / Pro / Con / Judge")

    with st.sidebar:
        st.header("Configuration")
        st.write(f"**Topic:** {debate_cfg.topic}")
        st.write(f"**Pings per side:** {debate_cfg.pings_per_side}")
        st.write(f"**Word budget:** {debate_cfg.ping_max_words}")
        st.divider()
        st.write("**Pro** ← " + setup.agents["pro"].provider)
        st.write("**Con** ← " + setup.agents["con"].provider)
        st.write("**Judge** ← " + setup.agents["judge"].provider)
        st.divider()
        run_btn = st.button("Start debate", type="primary", use_container_width=True)

    progress_placeholder = st.empty()

    if run_btn:
        st.session_state["last_run"] = None
        progress_placeholder.info("Spawning agents…")
        try:
            result = _stream_debate_blocking(progress_placeholder)
            st.session_state["last_run"] = result
            progress_placeholder.success("Debate complete.")
        except Exception as exc:
            progress_placeholder.error(f"Debate failed: {exc}")
            st.exception(exc)
    elif st.session_state.get("last_run"):
        st.info("Showing last run. Click **Start debate** for a new one.")
        for msg in st.session_state["last_run"].get("transcript", []):
            _render_argument(msg)
        if st.session_state["last_run"].get("verdict"):
            _render_verdict(st.session_state["last_run"]["verdict"])


main()
