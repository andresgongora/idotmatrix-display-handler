"""
dmd.protocol — Packet builders and image pipeline for IDM LED display.

Sub-modules:
  framing    Low-level packet framing (packet())
  commands   Control commands (power, brightness, clock, pixel, modes)
  image      Static image encoding (load_png, pil_to_png, build_image_payload)
  gif        Animated GIF encoding (load_gif, frames_to_gif, build_gif_chunks,
             make_playlist_gif, build_slot_gif_packet)
  pipeline   Composable image transform stages (Stage, FrameSeq, load_image,
             load_frames, resize, make_correct_stage, override_fps,
             encode_gif, encode_png, image_pipeline, gif_pipeline)
  color      Per-channel color correction (ColorCorrection)
"""
