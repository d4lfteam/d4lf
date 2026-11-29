"""Platform TTS named-pipe backend; a no-op outside Windows."""

import sys

if sys.platform == "win32":
    from .windows import create_pipe, read_pipe, start_connection
else:
    from .noop import create_pipe, read_pipe, start_connection

__all__ = ["create_pipe", "read_pipe", "start_connection"]
