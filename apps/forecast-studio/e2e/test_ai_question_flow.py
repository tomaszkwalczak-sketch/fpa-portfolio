"""The AI's one clarifying question in a real browser (milestone 4.10g2): an ambiguous description gets one question with clickable answers
before anything is proposed; the answer is a second run; question and answer stay in the history (this browser only).

The Claude stand-in (fake_claude.py) asks when a description says "from March" and translates it once an answer is there.
"""

from __future__ import annotations

import re

import flow
from playwright.sync_api import expect
from test_publish_flow import page  # noqa: F401  (fixture)


def test_an_ambiguous_request_asks_one_question_and_the_answer_goes_back(page, site, database, claude):  # noqa: F811
    flow.open_app(page, site)
    flow.open_page(page, "scenarios")
    box = page.get_by_test_id("ai-box")
    request = "We hire 20 sales people from March"
    sent = len(claude.requests)
    box.get_by_label("Describe a scenario in plain English").fill(request)
    box.get_by_role("button", name="Generate").click()

    # the question comes first: two answers to click, no proposal, and it says answering uses one more run
    question = box.get_by_test_id("ai-question")
    expect(question).to_be_visible(timeout=flow.SLOW)
    expect(question).to_contain_text("Is the 20 for March only, or for every month from March?")
    expect(question.get_by_test_id("ai-answer")).to_have_count(2)
    expect(question).to_contain_text("Answering uses 1 AI run")
    expect(box.get_by_test_id("ai-result")).to_have_count(0)
    assert len(claude.requests) == sent + 1

    # the history already holds the question; a click on the answer is the second request
    expect(page.get_by_test_id("ai-history")).to_contain_text("Asked a question")
    question.get_by_test_id("ai-answer").filter(has_text="Only in March").click()
    result = box.get_by_test_id("ai-result")
    expect(result).to_be_visible(timeout=flow.SLOW)
    expect(box.get_by_test_id("ai-question")).to_have_count(0)
    assert len(claude.requests) == sent + 2
    again = claude.requests[-1]["messages"][0]["content"]
    assert "<answer>\n20 hires in March only\n</answer>" in again and request in again

    # question and answer are in the history, in this browser only
    history = page.get_by_test_id("ai-history")
    history.get_by_role("button", name=re.compile("We hire 20 sales")).click()
    expect(history.get_by_test_id("ai-history-asked")).to_contain_text("You were asked: Is the 20 for March only")
    expect(history.get_by_test_id("ai-history-asked")).to_contain_text("You answered: Only in March")
    stored = page.evaluate("localStorage.getItem('fs.aiHistory')")
    assert "Only in March" in stored
    assert page.problems == []
