from contextlib import asynccontextmanager
from pathlib import Path
import os,sqlite3,threading,re
from fastapi import FastAPI,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from .actions import Actions,TOOLS
from .graph import build_graph
from .models import ChatIn,Confirmation

def create_app(data_dir=None):
    root=Path(data_dir or os.getenv("DATA_DIR","./data/runtime")); root.mkdir(parents=True,exist_ok=True)
    actions=Actions(root/"domain.sqlite")
    conn=sqlite3.connect(root/"checkpoints.sqlite",check_same_thread=False)
    graph=build_graph(SqliteSaver(conn),actions)
    # Single worker MVP; serialize graph transitions to prevent double version writes.
    lock=threading.RLock()
    @asynccontextmanager
    async def lifespan(app):
        yield
        conn.close()
    app=FastAPI(title="Arya Travel Agent",version="0.1.0",lifespan=lifespan)
    app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:3000","http://127.0.0.1:3000"],allow_methods=["GET","POST"],allow_headers=["Content-Type"])
    def config(s): return {"configurable":{"thread_id":s}}
    def ensure(s):
        if not actions.exists(s): raise HTTPException(404,"Unknown session")
    def view(s):
        snapshot=graph.get_state(config(s)); state=snapshot.values
        a=state.get("action")
        if a: a=actions.get(s,a["id"])
        return {"session_id":s,"reply":state.get("reply","Tell me about your next trip."),"profile":state.get("profile",{}),
                "plan":state.get("plan"),"action":a,"awaiting_confirmation":bool(snapshot.next),
                "mode":state.get("extraction_mode","not_started"),"logs":actions.logs(s)}
    @app.get("/health")
    def health(): return {"status":"ok","email_mode":os.getenv("EMAIL_MODE","smtp"),"llm_configured":bool(os.getenv("OPENAI_API_KEY"))}
    @app.post("/sessions")
    def create(): return {"session_id":actions.session()}
    @app.get("/sessions/{sid}")
    def get(sid:str):
        ensure(sid)
        with lock: return view(sid)
    @app.get("/sessions/{sid}/versions")
    def versions(sid:str): ensure(sid); return actions.history(sid)
    @app.get("/tools")
    def tools(): return TOOLS
    @app.post("/sessions/{sid}/chat")
    def chat(sid:str,body:ChatIn):
        ensure(sid)
        with lock:
            if graph.get_state(config(sid)).next: raise HTTPException(409,"Review or reject pending action before continuing.")
            message=body.message
            if re.search(r"\b(?:\d[ -]?){12,19}\b|\b[A-Z]{5}\d{4}[A-Z]\b|\b[A-Z]\d{7}\b",message,re.I):
                raise HTTPException(400,"Do not enter passport, PAN or payment details.")
            graph.invoke({"thread":sid,"message":message},config(sid))
            return view(sid)
    @app.post("/sessions/{sid}/confirm")
    def confirm(sid:str,body:Confirmation):
        ensure(sid)
        with lock:
            try: a=actions.get(sid,body.action_id)
            except ValueError: raise HTTPException(404,"Action not found")
            if a["hash"]!=body.payload_hash: raise HTTPException(409,"Payload hash mismatch")
            snapshot=graph.get_state(config(sid))
            pending=snapshot.values.get("action")
            if not snapshot.next:
                if a["status"]!="pending": return view(sid)
                raise HTTPException(409,"No active confirmation")
            if not pending or pending["id"]!=a["id"]: raise HTTPException(409,"Action is not current")
            try: graph.invoke(Command(resume=body.model_dump()),config(sid))
            except ValueError as e: raise HTTPException(409,str(e))
            return view(sid)
    return app

app=create_app()
