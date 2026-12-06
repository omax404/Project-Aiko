"""Tests for watch-together mode in core/proactive.py."""
import asyncio

import pytest

from core.proactive import ProactiveAgent


class FakeVision:
    def __init__(self, descs):
        self.descs = list(descs)
        self.scene_prompt = None
        self._cached_description = "stale"

    async def scan_screen(self, force=False):
        return (self.descs.pop(0) if self.descs else "Screen unchanged"), None


class FakeMemory:
    def __init__(self):
        self.msgs = []

    def add_message(self, uid, role, text):
        self.msgs.append((uid, role, text))


class FakeBrain:
    def __init__(self, reply="Ooh, here we go!"):
        self.reply = reply
        self.calls = 0
        self.memory = FakeMemory()

    async def chat(self, prompt, **kwargs):
        self.calls += 1
        return (self.reply, "happy")


def make_agent(descs, reply="Ooh, here we go!"):
    agent = ProactiveAgent(FakeBrain(reply), FakeVision(descs), None, None)
    agent.sent = []

    async def fake_send(text, emotion="neutral", force=False):
        agent.sent.append((text, emotion, force))

    agent._send_proactive = fake_send
    agent._watch_prev_desc = ""
    agent._watch_pending = False
    agent._watch_last_comment = 0.0
    return agent


def test_scene_similarity_bounds():
    sim = ProactiveAgent._scene_similarity
    assert sim("a man runs", "a man runs") == 1.0
    assert sim("a man runs", "totally different words") == 0.0
    assert sim("", "anything") == 0.0


async def test_comments_on_new_scene_and_forces_speech():
    agent = make_agent(["A hero stands on a cliff at sunset"])
    await agent._watch_step()
    assert len(agent.sent) == 1
    assert agent.sent[0][2] is True  # force=True bypasses proactive-speech gate
    assert agent.brain.memory.msgs[-1][1] == "assistant"


async def test_same_scene_does_not_comment_again():
    scene = "A hero stands on a cliff at sunset"
    agent = make_agent([scene, scene])
    await agent._watch_step()
    agent._watch_last_comment = 0.0  # even with cooldown elapsed
    await agent._watch_step()
    assert agent.brain.calls == 1


async def test_cooldown_blocks_second_comment():
    agent = make_agent(["A hero stands on a cliff at sunset", "Two cars race through a crowded city street"])
    await agent._watch_step()
    await agent._watch_step()  # new scene, but inside the 55s cooldown
    assert len(agent.sent) == 1
    assert agent._watch_pending is True  # remembered, will comment after cooldown


async def test_silent_reply_is_not_sent():
    agent = make_agent(["A quiet empty hallway with flickering lights"], reply="...")
    await agent._watch_step()
    assert agent.sent == []


async def test_provider_error_is_skipped():
    agent = make_agent(["Visual scan temporarily unavailable."])
    await agent._watch_step()
    assert agent.brain.calls == 0


async def test_set_watch_toggles_prompt_and_task():
    agent = make_agent([])
    assert agent.set_watch(True) is True
    assert agent.vision.scene_prompt == ProactiveAgent.WATCH_SCENE_PROMPT
    assert agent._watch_task is not None
    agent.set_watch(False)
    assert agent.vision.scene_prompt is None
    await asyncio.sleep(0)
