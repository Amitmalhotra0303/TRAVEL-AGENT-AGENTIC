"""Sandbox-only action boundary. Claim once; never auto-resend an ambiguous SMTP result."""
import hashlib,json,os,smtplib,sqlite3,uuid
from datetime import datetime,timezone,date,timedelta
from email.message import EmailMessage
from pathlib import Path
from pydantic import BaseModel,Field,ConfigDict

def now(): return datetime.now(timezone.utc).isoformat()
def digest(payload): return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()

class Enquiry(BaseModel):
    model_config=ConfigDict(extra="forbid")
    hotel: str
    check_in: str
    check_out: str
    guests: int=Field(ge=1,le=12)
    rooms: int=Field(ge=1,le=6)
    room_preference: str
    room_budget_inr_per_night: int=Field(gt=0)
    recipient: str
    subject: str
    body: str
    itinerary_version: int

TOOLS={
 "search_candidates":{"risk":"low","confirmation":False,"stages":["draft"],"schema":{"type":"object","properties":{}}},
 "send_hotel_enquiry":{"risk":"medium","confirmation":True,"stages":["draft"],"schema":Enquiry.model_json_schema()}
}

class Actions:
    def __init__(self, db):
        self.db=str(db); Path(self.db).parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, thread TEXT NOT NULL, hash TEXT NOT NULL,
                payload TEXT NOT NULL, status TEXT NOT NULL, detail TEXT, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, thread TEXT NOT NULL,
                action_id TEXT, event TEXT NOT NULL, detail TEXT NOT NULL, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS versions(thread TEXT NOT NULL, version INTEGER NOT NULL, plan TEXT NOT NULL,
                PRIMARY KEY(thread,version));
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, created TEXT NOT NULL);
            """)
    def connect(self):
        c=sqlite3.connect(self.db,timeout=15); c.row_factory=sqlite3.Row; return c
    def event(self,c,thread,aid,event,detail=""):
        c.execute("INSERT INTO audit(thread,action_id,event,detail,created) VALUES(?,?,?,?,?)",(thread,aid,event,detail,now()))
    def session(self):
        s=str(uuid.uuid4())
        with self.connect() as c: c.execute("INSERT INTO sessions VALUES(?,?)",(s,now()))
        return s
    def exists(self,thread):
        with self.connect() as c: return bool(c.execute("SELECT 1 FROM sessions WHERE id=?",(thread,)).fetchone())
    def save_plan(self,thread,plan):
        with self.connect() as c:
            c.execute("INSERT INTO versions VALUES(?,?,?)",(thread,plan["version"],json.dumps(plan)))
            self.event(c,thread,None,"itinerary_saved",str(plan["version"]))
    def history(self,thread):
        with self.connect() as c: return [json.loads(x["plan"]) for x in c.execute("SELECT plan FROM versions WHERE thread=? ORDER BY version",(thread,))]
    def propose(self,thread,plan,room=None):
        p=plan["profile"]; h=plan["hotel"]; ci=date.fromisoformat(p["start_date"]); co=ci+timedelta(days=p["duration_days"]-1)
        # Recipient is never read from user/model content. Only reserved .test or .invalid domains.
        recipient=os.getenv("SANDBOX_RECIPIENT","hotel@example.test")
        if not self.allowed_recipient(recipient): raise ValueError("Sandbox recipient must end in .test or .invalid")
        room=room or p.get("hotel_preference") or "Standard double / twin, subject to availability"
        room=" ".join(room.split())[:100]
        rooms=(p["travellers"]+1)//2
        subject=f"[SANDBOX] Room enquiry — {h['name']}"
        body=f"Hello,\n\nThis is a TEST enquiry only, not a booking.\nHotel: {h['name']}\nCheck-in: {ci}\nCheck-out: {co}\nGuests: {p['travellers']}\nRooms: {rooms}\nRoom preference: {room}\nIndicative budget: INR {h['estimated_inr']} per room/night.\nPlease advise availability, total price and cancellation terms.\nNo booking or charge is authorized.\n"
        payload=Enquiry(hotel=h["name"],check_in=str(ci),check_out=str(co),guests=p["travellers"],rooms=rooms,room_preference=room,
            room_budget_inr_per_night=h["estimated_inr"],recipient=recipient,subject=subject,body=body,itinerary_version=plan["version"]).model_dump()
        aid=str(uuid.uuid4()); ph=digest(payload)
        with self.connect() as c:
            c.execute("INSERT INTO actions VALUES(?,?,?,?,?,?,?)",(aid,thread,ph,json.dumps(payload),"pending",None,now()))
            self.event(c,thread,aid,"proposed",ph)
        return self.get(thread,aid)
    @staticmethod
    def allowed_recipient(address):
        return address.count("@")==1 and address.rsplit("@",1)[1].lower().endswith((".test",".invalid")) and not any(c in address for c in "\r\n ,;")
    def get(self,thread,aid):
        with self.connect() as c:
            row=c.execute("SELECT * FROM actions WHERE id=? AND thread=?",(aid,thread)).fetchone()
        if not row: raise ValueError("Action not found")
        result=dict(row); result["payload"]=json.loads(result["payload"]); return result
    def logs(self,thread):
        with self.connect() as c: return [dict(r) for r in c.execute("SELECT * FROM audit WHERE thread=? ORDER BY seq",(thread,))]
    def complete(self,thread,action_id,payload_hash,approve,version):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM actions WHERE id=? AND thread=?",(action_id,thread)).fetchone()
            if not row: raise ValueError("Action not found")
            payload=json.loads(row["payload"])
            if row["hash"]!=payload_hash or digest(payload)!=payload_hash: raise ValueError("Consent hash mismatch")
            if row["status"]!="pending": return self.get(thread,action_id)
            if version!=payload["itinerary_version"]: raise ValueError("Stale itinerary")
            outcome="executing" if approve else "rejected"
            c.execute("UPDATE actions SET status=? WHERE id=?",(outcome,action_id))
            self.event(c,thread,action_id,"approved" if approve else "rejected",payload_hash)
        if approve:
            status,detail=self.send(payload,action_id)
            with self.connect() as c:
                c.execute("UPDATE actions SET status=?,detail=? WHERE id=?",(status,detail,action_id))
                self.event(c,thread,action_id,status,detail)
        return self.get(thread,action_id)
    def send(self,payload,aid):
        p=Enquiry.model_validate(payload)
        if not self.allowed_recipient(p.recipient) or p.recipient!=os.getenv("SANDBOX_RECIPIENT","hotel@example.test"):
            return "blocked","Recipient is not allowlisted"
        mode=os.getenv("EMAIL_MODE","smtp")
        if mode=="simulate": return "simulated","No SMTP connection; simulated only."
        if mode!="smtp": return "failed","Invalid email mode."
        host=os.getenv("SMTP_HOST","mailpit")
        if host not in ("mailpit","localhost","127.0.0.1","::1"): return "blocked","SMTP sandbox host not allowed."
        msg=EmailMessage(); msg["From"]="arya@example.test"; msg["To"]=p.recipient; msg["Subject"]=p.subject
        msg["Message-ID"]=f"<{aid}@arya.example.test>"; msg.set_content(p.body)
        try:
            smtp=smtplib.SMTP(host,int(os.getenv("SMTP_PORT","1025")),timeout=5)
        except (OSError,smtplib.SMTPException): return "failed","Could not connect to sandbox SMTP."
        try:
            refused=smtp.send_message(msg)
            if refused: return "failed","Sandbox recipient refused."
            return "accepted","SMTP sandbox accepted message; hotel not booked."
        except smtplib.SMTPRecipientsRefused: return "failed","Sandbox recipient refused."
        except (OSError,smtplib.SMTPException): return "uncertain","SMTP outcome uncertain; reconcile in sandbox inbox; no automatic retry."
        finally:
            try: smtp.close()
            except OSError: pass
