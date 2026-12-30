import asyncio, os, pathlib, sys, tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def test():
    with tempfile.TemporaryDirectory() as root:
        params=StdioServerParameters(command=sys.executable,args=[str(pathlib.Path(__file__).with_name('mcp_server.py'))],env=dict(os.environ,NAUM_DIRECTOR_ROOT=root))
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                await session.initialize()
                names={x.name for x in (await session.list_tools()).tools}
                assert {'director_create','director_list','director_get','director_update','director_render'}<=names
                spec={'format':'9:16','scenes':[{'duration':.5,'title':'MCP QA'}]}
                result=await session.call_tool('director_create',{'spec':spec})
                assert not result.isError
                import json
                data=result.structuredContent or json.loads(result.content[0].text)
                pid=data['id']
                result=await session.call_tool('director_render',{'project_id':pid,'expected_revision':1,'preview':True})
                assert not result.isError
                data=result.structuredContent or json.loads(result.content[0].text)
                assert data['qa']['status']=='PASS'
                print('MCP handshake, discovery, creation and render: PASS')
if __name__=='__main__': asyncio.run(test())
