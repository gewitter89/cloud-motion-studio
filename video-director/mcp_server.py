"""Optional official MCP SDK adapter; stdio only, one trusted local user."""
import os, threading
from project_store import Store

def main():
    from mcp.server.fastmcp import FastMCP
    store=Store(os.environ['NAUM_DIRECTOR_ROOT']); lock=threading.Lock()
    mcp=FastMCP('NAUM Video Director')
    @mcp.tool()
    def director_create(spec:dict)->dict:
        """Create a new editable project. Assets may be provisioned separately by the owner."""
        with lock: return store.create(spec)
    @mcp.tool()
    def director_list()->list[dict]:
        """List up to 100 local projects."""
        with lock: return store.list()
    @mcp.tool()
    def director_get(project_id:str)->dict:
        """Read project and revision."""
        with lock: return store.get(project_id)
    @mcp.tool()
    def director_update(project_id:str,expected_revision:int,spec:dict)->dict:
        """Replace spec only if revision matches; retain previous revision."""
        with lock: return store.update(project_id,expected_revision,spec)
    @mcp.tool()
    def director_render(project_id:str,expected_revision:int,preview:bool=True)->dict:
        """Render one project; return local artifact ID and technical QA, not a public download URL."""
        with lock: return store.render(project_id,expected_revision,preview)
    mcp.run(transport='stdio')
if __name__=='__main__': main()
