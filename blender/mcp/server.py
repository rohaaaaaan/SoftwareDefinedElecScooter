import asyncio
import json
import struct
import sys

from mcp.server import Server
import mcp.types as types

# Blender Socket Config
BLENDER_HOST = '127.0.0.1'
BLENDER_PORT = 8081


async def send_to_blender(code: str) -> dict:
    """Send code to Blender via length-prefixed TCP socket."""
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(BLENDER_HOST, BLENDER_PORT),
        timeout=5.0
    )

    # Send length-prefixed message
    encoded = code.encode('utf-8')
    writer.write(struct.pack('>I', len(encoded)) + encoded)
    await writer.drain()

    # Read length-prefixed response
    raw_len = await asyncio.wait_for(reader.readexactly(4), timeout=60.0)
    msg_len = struct.unpack('>I', raw_len)[0]
    raw_data = await asyncio.wait_for(reader.readexactly(msg_len), timeout=60.0)

    writer.close()
    await writer.wait_closed()

    return json.loads(raw_data.decode('utf-8'))


class BlenderMCP:
    def __init__(self):
        self.server = Server("blender-mcp")

        @self.server.list_tools()
        async def list_tools() -> list[types.Tool]:
            return [
                types.Tool(
                    name="execute_blender_code",
                    description="Execute Python code inside the running Blender instance. Use this to manipulate the scene, creating objects, changing materials, etc. Result is returned as text.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "code": {
                                "type": "string",
                                "description": "Python code to execute. Can use 'bpy', 'bmesh', 'math', etc.",
                            },
                        },
                        "required": ["code"],
                    },
                ),
                types.Tool(
                    name="get_scene_summary",
                    description="Get a summary of objects in the current Blender scene.",
                    inputSchema={
                        "type": "object",
                        "properties": {},
                    },
                ),
            ]

        @self.server.call_tool()
        async def call_tool(
            name: str, arguments: dict
        ) -> list[types.TextContent]:
            if name == "execute_blender_code":
                code = arguments.get("code", "")
                if not code:
                    raise ValueError("Code is required")
            elif name == "get_scene_summary":
                code = (
                    "import bpy\n"
                    "for obj in bpy.data.objects:\n"
                    "    print(f'{obj.name} ({obj.type}) loc={tuple(round(v,3) for v in obj.location)}')\n"
                )
            else:
                raise ValueError(f"Unknown tool: {name}")

            try:
                result = await send_to_blender(code)
            except asyncio.TimeoutError:
                return [types.TextContent(type="text", text="Timeout connecting to Blender. Is the addon running?")]
            except ConnectionRefusedError:
                return [types.TextContent(type="text", text="Connection refused. Is Blender open with the MCP addon?")]
            except Exception as e:
                return [types.TextContent(type="text", text=f"Error: {e}")]

            status = result.get("status", "error")
            output = result.get("output", "")

            if status == "error":
                return [types.TextContent(type="text", text=f"Blender error:\n{output}")]
            return [types.TextContent(type="text", text=output if output.strip() else "Success (no output)")]

    async def run(self):
        from mcp.server.stdio import stdio_server
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options(),
            )


if __name__ == "__main__":
    mcp = BlenderMCP()
    asyncio.run(mcp.run())
