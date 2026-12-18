import asyncio
import hashlib
import json
import sys
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .models import ToolStep

ALLOWED = {"search_knowledge", "get_metrics", "estimate_savings"}

class MCPTools:
    def __init__(self, settings, store):
        self.settings = settings
        self.store = store
        self.cache = None

    async def start(self):
        if self.settings.redis_url:
            from redis.asyncio import Redis
            self.cache = Redis.from_url(self.settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
            try:
                await self.cache.ping()
            except Exception:
                await self.cache.aclose()
                self.cache = None

    async def close(self):
        if self.cache:
            await self.cache.aclose()

    @asynccontextmanager
    async def session(self):
        server = StdioServerParameters(command=sys.executable, args=["-m","app.mcp_server"])
        async with stdio_client(server) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session

    async def execute_one(self, rid, step: ToolStep, session):
        name = step.tool
        if name not in ALLOWED:
            raise ValueError("Tool not allowed")
        cache_key = "agentops:tool:v1:" + hashlib.sha256(json.dumps(step.model_dump(),sort_keys=True).encode()).hexdigest()
        if self.cache:
            try:
                value = await self.cache.get(cache_key)
                if value:
                    self.store.event(rid,"execution",f"{name}: cache hit",tool=name)
                    return {"tool":name,"ok":True,"data":json.loads(value),"cached":True}
            except Exception:
                pass
        for attempt in range(1,4):
            self.store.event(rid,"execution",f"{name}: attempt {attempt}",tool=name,attempt=attempt)
            try:
                result = await asyncio.wait_for(session.call_tool(name, {"query":step.query}),self.settings.tool_timeout)
                if result.isError:
                    raise RuntimeError("MCP tool returned an error")
                data = result.structuredContent
                if data is None:
                    # FastMCP may serialize dict returns as a JSON text content block.
                    if len(result.content) == 1 and getattr(result.content[0], "type", "") == "text":
                        try:
                            data = json.loads(result.content[0].text)
                        except (ValueError, TypeError):
                            data = {"text":result.content[0].text}
                    else:
                        data = {"content":[c.model_dump(mode="json") for c in result.content]}
                if not isinstance(data, dict):
                    data = {"value":data}
                if self.cache:
                    try:
                        await self.cache.set(cache_key, json.dumps(data), ex=120)
                    except Exception:
                        pass
                self.store.event(rid,"execution",f"{name}: completed",tool=name,attempt=attempt)
                return {"tool":name,"ok":True,"data":data,"cached":False}
            except Exception as exc:
                self.store.event(rid,"execution",f"{name}: {type(exc).__name__}",level="warning",tool=name,attempt=attempt)
                if attempt < 3:
                    await asyncio.sleep(.25 * 2**(attempt-1))
        return {"tool":name,"ok":False,"error":"Tool failed after three attempts"}

    async def execute(self, rid, steps):
        async with self.session() as session:
            advertised = {t.name for t in (await session.list_tools()).tools}
            if any(step.tool not in advertised for step in steps):
                raise RuntimeError("Planned tool unavailable on MCP server")
            return await asyncio.gather(*(self.execute_one(rid,step,session) for step in steps))
