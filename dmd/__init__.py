"""dmd — HAL for IDM LED pixel display over Bluetooth."""

from dmd.display import Display
from dmd.protocol.gif import make_playlist_gif

__version__ = "0.1.0"
__all__ = ["Display", "make_playlist_gif"]
