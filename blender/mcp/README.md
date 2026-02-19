# Blender MCP Setup Guide

This folder contains a custom Model Context Protocol (MCP) server for Blender. It allows AI agents to control your running Blender instance via Python commands.

## Components
1.  **Blender Addon (`blender_socket_addon.py`)**: Runs inside Blender, listens for commands on `localhost:8081`, and executes them in the main thread.
2.  **MCP Server (`server.py`)**: Runs independently, acts as an MCP server for the AI, and forwards commands to the Blender addon.

## Installation Steps

### 1. Install Python Dependencies
Open a terminal in `sdes/blender/mcp` and run:
```bash
pip install -r requirements.txt
```

### 2. Run the Blender Addon
1.  Open Blender (3.0+).
2.  Go to the **Scripting** workspace.
3.  Open `sdes/blender/mcp/blender_socket_addon.py`.
4.  Press **Run Script** (Alt+P).
    *   You should see `[MCP] Listening on 127.0.0.1:8081` in the system console (Window > Toggle System Console on Windows).
    *   *Note: To make this permanent, you can install the file as an Add-on in Edit > Preferences.*

### 3. Configure Antigravity Client
Add the following configuration to your MCP settings file (typically `mcp_config.json` or similar in your client):

```json
{
  "mcpServers": {
    "blender": {
      "command": "python",
      "args": [
        "c:\\Users\\rohan\\.gemini\\antigravity\\playground\\My resume\\sdes\\blender\\mcp\\server.py"
      ],
      "env": {
        "PYTHONPATH": "c:\\Users\\rohan\\.gemini\\antigravity\\playground\\My resume\\sdes"
      }
    }
  }
}
```
*Adjust paths if necessary.*

### 4. Restart Client
Restart your AI client/IDE. The agent will now have access to the `execute_blender_code` tool!

## Usage Example
You can ask the agent:
> "Create a cube at (0,0,5) in Blender"
> "Change the material of 'Cube' to red"
> "List all objects in the scene"
