"""Local stdio MCP adapter; no approval or sending tool exposed."""
import os,httpx
from mcp.server.fastmcp import FastMCP
mcp=FastMCP("Arya Travel Agent")
BASE=os.getenv("ARYA_API_URL","http://localhost:8000")
async def call(method,path,body=None):
    async with httpx.AsyncClient(timeout=90) as c:
        r=await c.request(method,BASE+path,json=body); r.raise_for_status(); return r.json()
@mcp.tool()
async def create_trip_session()->dict:
    """Create a new session (retain the returned session ID)."""
    return await call("POST","/sessions")
@mcp.tool()
async def plan_or_refine(session_id:str,message:str)->dict:
    """Plan, edit, or draft enquiry. External email requires explicit approval in web UI."""
    return await call("POST",f"/sessions/{session_id}/chat",{"message":message})
@mcp.tool()
async def get_trip(session_id:str)->dict:
    """Read itinerary and audit log. Never sends messages."""
    return await call("GET",f"/sessions/{session_id}")
if __name__=="__main__": mcp.run()
