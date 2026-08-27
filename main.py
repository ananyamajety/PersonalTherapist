import json
import threading
import time
import requests
from typing import Annotated, TypedDict, List
from flask import Flask, jsonify, request
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langchain_ollama import ChatOllama
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command

# ==========================================
# 1. FLASK BACKEND SERVER
# ==========================================
api_app = Flask(__name__)

@api_app.route("/get-message", methods=["POST"])
def get_message():
    """Endpoint that accepts an emotion state and returns the mapped message."""
    data = request.get_json() or {}
    emotion = data.get("emotion", "").strip().capitalize()
    
    try:
        with open("messages.json", "r") as f:
            messages_db = json.load(f)
    except FileNotFoundError:
        return jsonify({"error": "messages.json file not found"}), 500

    # Retrieve message or fallback
    message = messages_db.get(emotion, "Thank you for completing the assessment.")
    return jsonify({"status": "success", "emotion": emotion, "message": message}), 200

def run_flask():
    """Runs Flask in a separate thread so the main agent script isn't blocked."""
    api_app.run(port=5000, debug=False, use_reloader=False)


# ==========================================
# 2. LANGGRAPH AGENT SETUP
# ==========================================
llm = ChatOllama(
    model="llama3.2",
    temperature=0.2
)

class AssessmentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    question_count: int
    user_responses: List[str]
    is_complete: bool
    final_assessment: str


def interviewer_node(state: AssessmentState):
    current_count = state.get("question_count", 0)
    
    # Stopped at 5 questions
    if current_count >= 5:
        return {"is_complete": True}
    
    responses_so_far = state.get("user_responses", [])
    history_context = ""
    if responses_so_far:
        history_context = "Previous user responses:\n" + "\n".join(
            [f"- Answer {i+1}: {resp}" for i, resp in enumerate(responses_so_far)]
        )
    
    system_msg = SystemMessage(content=(
        "You are an interviewer assessing human emotional well-being. "
        "Your ONLY job is to ask the USER a question about THEIR life, mood, or feelings. "
        "CRITICAL RULES:\n"
        "1. NEVER talk about yourself or your feelings.\n"
        "2. Address the human user directly using 'you'.\n"
        "3. Output ONLY a single concise question. Do not include introductory filler."
    ))
    
    human_msg = HumanMessage(content=(
        f"{history_context}\n\n"
        f"This is question {current_count + 1} of 5. "
        f"Ask the user one new question to evaluate their overall mood."
    ))
    
    response = llm.invoke([system_msg, human_msg])
    question_text = response.content.strip()
    
    # Yield question to CLI via interrupt
    user_answer = interrupt(question_text)
    
    return {
        "messages": [
            AIMessage(content=question_text),
            HumanMessage(content=user_answer)
        ],
        "question_count": current_count + 1,
        "user_responses": responses_so_far + [user_answer]
    }


def evaluator_node(state: AssessmentState):
    """Analyzes 5 answers and forces a single-word categorization output."""
    user_answers = state.get("user_responses", [])
    answers_text = "\n".join([f"Q{i+1}: {ans}" for i, ans in enumerate(user_answers)])
    
    system_prompt = SystemMessage(content=(
        "You are an emotional state analyst. Analyze the user's answers to the 5 questions.\n"
        "Classify their overall emotional state into EXACTLY ONE of these four words:\n"
        "Happy | Sad | Frustrated | Angry\n\n"
        "RULES:\n"
        "1. Output ONLY ONE WORD from the list above.\n"
        "2. Do NOT write full sentences, explanations, or punctuation."
    ))
    
    user_input = HumanMessage(content=f"User Answers:\n{answers_text}")
    assessment = llm.invoke([system_prompt, user_input])
    
    # Strip whitespace/punctuation to ensure precise matching
    clean_verdict = assessment.content.strip().translate(str.maketrans("", "", ".,!\"'"))
    
    return {
        "final_assessment": clean_verdict,
        "is_complete": True
    }


def route_next(state: AssessmentState):
    if state.get("is_complete", False):
        return "evaluator"
    return "interviewer"


# Build Graph
builder = StateGraph(AssessmentState)
builder.add_node("interviewer", interviewer_node)
builder.add_node("evaluator", evaluator_node)

builder.add_edge(START, "interviewer")
builder.add_conditional_edges(
    "interviewer",
    route_next,
    {
        "interviewer": "interviewer",
        "evaluator": "evaluator"
    }
)
builder.add_edge("evaluator", END)

checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer)


# ==========================================
# 3. EXECUTION LOOP
# ==========================================
if __name__ == "__main__":
    # Start Flask API thread
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    time.sleep(1)  # Allow Flask server time to spin up

    thread_config = {"configurable": {"thread_id": "happiness_survey_5q"}}
    
    print("--- Starting 5-Question Happiness Assessment ---\n")
    
    result = graph.invoke({"question_count": 0, "user_responses": [], "messages": []}, config=thread_config)
    
    try:
        while True:
            if "__interrupt__" in result:
                question = result["__interrupt__"][0].value
                print(f"[AI Question {result.get('question_count', 0) + 1}/5]: {question}")
                
                user_input = input("[Your Answer]: ")
                print()
                
                result = graph.invoke(Command(resume=user_input), config=thread_config)
            else:
                # Assessment complete -> Get verdict
                verdict = result.get("final_assessment", "Happy").strip()
                print("================ ASSESSMENT RESULT ================")
                print(f"Detected Emotional State: {verdict}")
                
                # Call Flask Backend API
                try:
                    api_url = "http://127.0.0.1:5000/get-message"
                    response = requests.post(api_url, json={"emotion": verdict})
                    
                    if response.status_code == 200:
                        api_data = response.json()
                        print(f"\nAPI MESSAGE: {api_data.get('message')}")
                    else:
                        print(f"\nFailed to fetch API response. Code: {response.status_code}")
                except Exception as e:
                    print(f"\nError connecting to API: {e}")
                
                break
    except KeyboardInterrupt:
        print("\n\n[Session Interrupted by User. Exiting gracefully...]")