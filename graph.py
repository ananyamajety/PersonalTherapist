"""
graph.py
--------
Same interviewer/evaluator flow as the original console script, refactored
so the interrupt/resume cycle can be driven one HTTP request at a time
(one request per question) instead of blocking on console input.

Persistence: SqliteSaver keeps each session's graph state on disk, so
sessions survive a server restart. thread_id == session_id.
"""

import os
import sqlite3
from typing import Annotated, TypedDict, List

from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langchain_ollama import ChatOllama
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt

from config import Config

llm = ChatOllama(model=Config.LLM_MODEL, base_url=Config.OLLAMA_BASE_URL, temperature=0.2)


class AssessmentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    question_count: int
    user_responses: List[str]
    is_complete: bool
    final_assessment: str


def interviewer_node(state: AssessmentState):
    current_count = state.get("question_count", 0)

    if current_count >= Config.QUESTIONS_PER_SESSION:
        return {"is_complete": True}

    responses_so_far = state.get("user_responses", [])
    history_context = ""
    if responses_so_far:
        history_context = "Previous user responses:\n" + "\n".join(
            f"- Answer {i + 1}: {resp}" for i, resp in enumerate(responses_so_far)
        )

    system_msg = SystemMessage(content=(
        "You are a warm, supportive interviewer checking in on someone's emotional "
        "well-being. Your ONLY job is to ask the USER a question about THEIR life, "
        "mood, or feelings. CRITICAL RULES:\n"
        "1. NEVER talk about yourself.\n"
        "2. Address the user directly using 'you'.\n"
        "3. Output ONLY a single concise, gentle question. No filler."
    ))
    human_msg = HumanMessage(content=(
        f"{history_context}\n\n"
        f"This is question {current_count + 1} of {Config.QUESTIONS_PER_SESSION}. "
        f"Ask one new question to gently evaluate their overall mood."
    ))

    response = llm.invoke([system_msg, human_msg])
    question_text = response.content.strip()

    user_answer = interrupt(question_text)

    return {
        "messages": [AIMessage(content=question_text), HumanMessage(content=user_answer)],
        "question_count": current_count + 1,
        "user_responses": responses_so_far + [user_answer],
    }


def evaluator_node(state: AssessmentState):
    user_answers = state.get("user_responses", [])
    answers_text = "\n".join(f"Q{i + 1}: {ans}" for i, ans in enumerate(user_answers))

    system_prompt = SystemMessage(content=(
        "You are an emotional state analyst. Analyze the user's answers.\n"
        "Classify their overall emotional state into EXACTLY ONE of these four words:\n"
        "Happy | Sad | Frustrated | Angry\n\n"
        "RULES:\n1. Output ONLY ONE WORD from the list above.\n"
        "2. No sentences, explanations, or punctuation."
    ))
    assessment = llm.invoke([system_prompt, HumanMessage(content=f"User Answers:\n{answers_text}")])
    clean_verdict = assessment.content.strip().translate(str.maketrans("", "", ".,!\"'"))

    if clean_verdict not in ("Happy", "Sad", "Frustrated", "Angry"):
        clean_verdict = "Happy"  # small-model safety net

    return {"final_assessment": clean_verdict, "is_complete": True}


def route_next(state: AssessmentState):
    return "evaluator" if state.get("is_complete", False) else "interviewer"


def build_graph():
    builder = StateGraph(AssessmentState)
    builder.add_node("interviewer", interviewer_node)
    builder.add_node("evaluator", evaluator_node)

    builder.add_edge(START, "interviewer")
    builder.add_conditional_edges(
        "interviewer", route_next, {"interviewer": "interviewer", "evaluator": "evaluator"}
    )
    builder.add_edge("evaluator", END)

    os.makedirs(Config.DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(Config.CHECKPOINT_DB, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return builder.compile(checkpointer=checkpointer)
