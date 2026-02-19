import bpy
import socket
import struct
import threading
import json
import traceback
import queue

bl_info = {
    "name": "SDES MCP Bridge",
    "blender": (3, 0, 0),
    "category": "Development",
    "description": "Allows external control via socket for MCP",
}

# Global state
server_thread = None
stop_event = threading.Event()
command_queue = queue.Queue()
HOST = '127.0.0.1'
PORT = 8081

def recv_msg(sock):
    """Receive a length-prefixed message."""
    raw_len = _recv_exactly(sock, 4)
    if not raw_len:
        return None
    msg_len = struct.unpack('>I', raw_len)[0]
    return _recv_exactly(sock, msg_len)

def _recv_exactly(sock, n):
    data = b''
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            return None
        data += chunk
    return data

def send_msg(sock, data):
    """Send a length-prefixed message."""
    raw = data if isinstance(data, bytes) else data.encode('utf-8')
    sock.sendall(struct.pack('>I', len(raw)) + raw)

class MCP_OT_Execute(bpy.types.Operator):
    """Execute queued commands in the main thread"""
    bl_idname = "mcp.execute_queue"
    bl_label = "Execute MCP Commands"
    
    _timer = None

    def modal(self, context, event):
        if event.type == 'TIMER':
            while not command_queue.empty():
                conn, code = command_queue.get()
                res = {"status": "success", "output": ""}
                
                from io import StringIO
                import sys
                old_stdout = sys.stdout
                redirected_output = sys.stdout = StringIO()

                try:
                    exec(code, {"bpy": bpy, "context": context, "math": __import__('math'), "bmesh": __import__('bmesh')})
                    res["output"] = redirected_output.getvalue()
                except Exception as e:
                    res["status"] = "error"
                    res["output"] = redirected_output.getvalue() + "\n" + "".join(traceback.format_exc())
                finally:
                    sys.stdout = old_stdout
                
                try:
                    send_msg(conn, json.dumps(res))
                    conn.close()
                except:
                    pass
                    
        return {'PASS_THROUGH'}

    def execute(self, context):
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"[MCP] Listening on {HOST}:{PORT}")
        
        while not stop_event.is_set():
            try:
                server.settimeout(1.0)
                conn, addr = server.accept()
                conn.settimeout(30.0)
                
                raw = recv_msg(conn)
                if raw is None:
                    conn.close()
                    continue
                
                code = raw.decode('utf-8')
                print(f"[MCP] Received {len(code)} bytes of code")
                command_queue.put((conn, code))
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[MCP] Server error: {e}")
                
    except Exception as e:
        print(f"[MCP] Bind error: {e}")
    finally:
        server.close()

def register():
    bpy.utils.register_class(MCP_OT_Execute)
    
    global server_thread
    stop_event.clear()
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()
    
    def start_op():
        try:
            bpy.ops.mcp.execute_queue()
        except:
            pass
            
    bpy.app.timers.register(start_op, first_interval=1.0)

def unregister():
    stop_event.set()
    bpy.utils.unregister_class(MCP_OT_Execute)
    if server_thread:
        server_thread.join(timeout=1.0)

if __name__ == "__main__":
    register()
