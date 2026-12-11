# setup_tool

The setup tool. It is used to install and configure the edge module for a store.

## Draw the entrance line and aisle areas

Use the Python 3.13 environment from the [repository setup](../README.md#development-setup). Copy `config/edge.example.toml` to a local configuration file outside the repository. Set the store ID and keep the recorded video outside the repository.

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m setup_tool.draw_areas --config ..\edge.local.toml --input "..\data\clips\scene_080_camera_0782.mp4" --at-seconds 307
```

`--at-seconds` selects the frame used for drawing and defaults to the first frame. The preview opens with any entrance line and aisle areas already present in the TOML. A setup file with a store ID and no entrance yet also opens.

1. Press **E**. Click both endpoints of the line across the entrance, then click a point on the inward side. The blue arrow points inward.
2. Press **A** and click the corners of an aisle floor area in order. Press **Enter** to close the polygon. Type the assigned aisle ID in the terminal and press **Enter**, then return focus to the preview. Repeat **A** for each aisle.
3. To correct a drawing in progress, use **Backspace** to remove the last point or **Esc** to cancel it. To change the entrance line, press **E** and draw it again. To change an existing aisle, click inside it, press **R**, and redraw it. **D** removes the selected aisle from the drawing.
4. Press **S** to save. The tool writes original-frame pixel coordinates even when the preview is scaled. Store, detector, tracker, entry confirmation, and dwell settings keep their existing values and comments.
5. Press **Q** or close the window. To check the result, run the command again with the same config and camera view. Existing geometry should reappear at the drawn positions.

The preview uses a single frame in memory. Saving updates the TOML file. Quitting discards drawing changes made after the last save.
