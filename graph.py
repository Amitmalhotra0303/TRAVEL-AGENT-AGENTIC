from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt
from .models import Profile
from .intent import extract,merge
from .planner import plan_trip,edit_trip

class State(TypedDict,total=False):
    thread: str
    message: str
    profile: dict
    plan: dict|None
    clarification_turns: int
    reply: str
    action: dict|None
    route: str
    extraction_mode: str

def build_graph(checkpointer,actions):
    def process(s):
        p=Profile.model_validate(s.get("profile",{}))
        old=s.get("plan")
        turn,mode=extract(s["message"],p,bool(old))
        base={"route":"done","extraction_mode":mode,"action":None}
        try:
            if turn.intent=="unsupported":
                return {**base,"reply":"I can plan trips and prepare sandbox hotel enquiries, but cannot book, pay, cancel or process sensitive ID/payment data."}
            if turn.intent=="chat":
                return {**base,"reply":"Tell me where you want to travel, your departure city, dates, duration, travellers and budget."}
            if turn.intent=="enquiry":
                if not old: return {**base,"reply":"Create an itinerary first so the enquiry uses verified selected details."}
                a=actions.propose(s["thread"],old,turn.room_preference)
                return {**base,"action":a,"route":"approve","reply":"Review this exact sandbox enquiry. Nothing is sent until you confirm."}
            if turn.intent=="edit":
                if not old: return {**base,"reply":"Create a trip first."}
                new=edit_trip(old,turn); actions.save_plan(s["thread"],new)
                return {**base,"plan":new,"reply":f"Updated itinerary v{new['version']}. Changes were checked against the estimated budget."}
            p=merge(p,turn.patch)
            required=["origin","destination","start_date","duration_days","travellers","budget_inr","pace"]
            missing=[x for x in required if getattr(p,x) is None]
            count=s.get("clarification_turns",0)
            if missing and count<2 and not old:
                prompts={"origin":"departure city","destination":"destination (Udaipur or Phuket; or say open-ended)","start_date":"start date (YYYY-MM-DD)","duration_days":"number of days","travellers":"number of travellers","budget_inr":"total budget in INR","pace":"pace (relaxed/balanced/packed)"}
                return {**base,"profile":p.model_dump(mode="json"),"clarification_turns":count+1,"reply":"Could you share "+", ".join(prompts[m] for m in missing)+"? Interests and food preferences are welcome too."}
            new=plan_trip(p,old["version"]+1 if old else 1)
            actions.save_plan(s["thread"],new)
            return {**base,"profile":new["profile"],"plan":new,"reply":f"Here is itinerary v{new['version']} for {new['profile']['destination']}. All prices are estimates, not live bookings. "+("The estimate fits your budget." if new["within_budget"] else "The estimate exceeds your budget.")+(" Assumptions: "+ "; ".join(new["assumptions"]) if new["assumptions"] else "")}
        except ValueError as e:
            return {**base,"reply":str(e)}
    def approval(s):
        # No side effect before interrupt; this node restarts on resume.
        a=s["action"]
        decision=interrupt({"action_id":a["id"],"payload_hash":a["hash"],"payload":a["payload"]})
        if decision["action_id"]!=a["id"] or decision["payload_hash"]!=a["hash"]:
            raise ValueError("Confirmation does not match the pending action.")
        result=actions.complete(s["thread"],a["id"],a["hash"],decision["approve"],s["plan"]["version"])
        return {"action":result,"route":"done","reply":f"Enquiry {result['status']}: {result['detail'] or 'No email sent.'} No hotel booking is confirmed."}
    g=StateGraph(State)
    g.add_node("process",process); g.add_node("approval",approval)
    g.add_edge(START,"process"); g.add_conditional_edges("process",lambda s:s["route"],{"done":END,"approve":"approval"})
    g.add_edge("approval",END)
    return g.compile(checkpointer=checkpointer)
